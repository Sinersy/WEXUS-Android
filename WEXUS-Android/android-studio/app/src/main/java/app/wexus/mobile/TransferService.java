package app.wexus.mobile;

import android.app.*;
import android.content.*;
import android.content.pm.ServiceInfo;
import android.net.*;
import android.os.*;
import android.provider.MediaStore;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.UUID;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLException;

/** Single durable file transfer. No credentials in preferences; reauthorize after process death. */
public final class TransferService extends Service {
    private static final String BASE="https://192.168.50.1/api/v1/", CHANNEL="wexus_transfers";
    private static final int NOTICE=120, CHUNK=4*1024*1024;
    private static final long MAX=20L*1024*1024*1024;
    static volatile String token="";
    static volatile boolean running=false, starting=false;
    private volatile boolean stopping;
    private volatile HttpsURLConnection active;
    private static final Object LOCK=new Object();
    private Thread worker; private long previousAt,previousSent;
    private PowerManager.WakeLock wake;
    static JSONObject status(Context c){synchronized(LOCK){try{return new JSONObject(c.getSharedPreferences("transfer",0).getString("job","{}"));}catch(Exception e){return new JSONObject();}}}
    private static void save(Context c,JSONObject j)throws IOException{synchronized(LOCK){if(!c.getSharedPreferences("transfer",0).edit().putString("job",j.toString()).commit())throw new IOException("Не удалось сохранить состояние");}}
    private static void set(JSONObject j,String key,Object value){try{j.put(key,value);}catch(JSONException e){throw new IllegalStateException(e);}}
    static boolean pending(JSONObject j){String s=j.optString("status");return !s.isEmpty()&&!s.equals("done")&&!s.equals("discarded");}
    static String create(Context c,String direction,String volume,String path,String name,Uri source)throws Exception{
      synchronized(LOCK){if(running||starting||pending(status(c)))throw new IOException("Сначала завершите или отмените предыдущую передачу");
       if(name.isEmpty()||name.equals(".")||name.equals("..")||name.contains("/")||name.contains("\\"))throw new IOException("Недопустимое имя файла");
       JSONObject j=new JSONObject();set(j,"id",UUID.randomUUID().toString().replace("-",""));set(j,"direction",direction);set(j,"volume",volume);set(j,"path",path);set(j,"name",name);set(j,"uri",source==null?"":source.toString());set(j,"status","queued");set(j,"sent",0);set(j,"total",0);save(c,j);return j.getString("id");}}
    static void launch(Context c)throws Exception{synchronized(LOCK){if(token.isEmpty())throw new IOException("Требуется авторизация");if(running||starting)return;if(!pending(status(c)))throw new IOException("Нет незавершённой операции");starting=true;try{c.startForegroundService(new Intent(c,TransferService.class).setAction("run"));}catch(Exception e){starting=false;throw e;}}}
    static void discard(Context c)throws Exception{synchronized(LOCK){if(running||starting)throw new IOException("Сначала приостановите передачу");JSONObject j=status(c);if(!pending(j))return;if(j.optString("direction").equals("upload")){
       // Do not release the session silently while offline; server retains it until explicit cleanup.
       String u=j.optString("uri");if(!u.isEmpty())try{c.getContentResolver().releasePersistableUriPermission(Uri.parse(u),Intent.FLAG_GRANT_READ_URI_PERMISSION);}catch(Exception ignored){}
      }else{new File(c.getFilesDir(),"transfer-"+j.optString("id")+".part").delete();String u=j.optString("publishUri");if(!u.isEmpty())try{Uri saved=Uri.parse(u);try(android.database.Cursor row=c.getContentResolver().query(saved,new String[]{MediaStore.MediaColumns.IS_PENDING},null,null,null)){if(row!=null&&row.moveToFirst()&&row.getInt(0)==1)c.getContentResolver().delete(saved,null,null);}}catch(Exception ignored){}}
      set(j,"status","discarded");save(c,j);}}
    @Override public IBinder onBind(Intent intent){return null;}
    @Override public int onStartCommand(Intent intent,int flags,int startId){
      if(intent!=null&&"pause".equals(intent.getAction())){stopping=true;HttpsURLConnection x=active;if(x!=null)x.disconnect();if(!running)stopSelf();return START_NOT_STICKY;}
      if(running)return START_NOT_STICKY;
      starting=false;JSONObject j=status(this); if(!pending(j)||token.isEmpty()){stopSelf();return START_NOT_STICKY;}
      NotificationManager nm=getSystemService(NotificationManager.class);nm.createNotificationChannel(new NotificationChannel(CHANNEL,"Передачи WEXUS",NotificationManager.IMPORTANCE_LOW));
      running=true;startForeground(NOTICE,notice(j),ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);stopping=false;
      PowerManager pm=getSystemService(PowerManager.class);wake=pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"WEXUS:transfer");wake.setReferenceCounted(false);wake.acquire(6*60*60*1000L);
      worker=new Thread(()->work(j),"WEXUS-transfer");worker.start();return START_NOT_STICKY;
    }
    private Notification notice(JSONObject j){Intent i=new Intent(this,MainActivity.class);PendingIntent open=PendingIntent.getActivity(this,0,i,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);Intent p=new Intent(this,TransferService.class).setAction("pause");PendingIntent pause=PendingIntent.getService(this,1,p,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);long total=j.optLong("total"),sent=j.optLong("sent");int percent=total>0?(int)Math.min(100,sent*100.0/total):0;return new Notification.Builder(this,CHANNEL).setSmallIcon(android.R.drawable.stat_sys_upload).setContentTitle("WEXUS · "+j.optString("name","Передача")).setContentText(j.optString("message","Подготовка")+" · "+percent+"%").setProgress(100,percent,total<=0).setOngoing(true).setOnlyAlertOnce(true).setContentIntent(open).addAction(new Notification.Action.Builder(null,"Пауза",pause).build()).build();}
    private void update(JSONObject j,String state,String msg,long sent,long total)throws IOException{long now=SystemClock.elapsedRealtime();long speed=state.equals("running")&&previousAt>0&&sent>=previousSent?(sent-previousSent)*1000/Math.max(1,now-previousAt):0;previousAt=now;previousSent=sent;set(j,"speed",speed);set(j,"status",state);set(j,"message",msg);set(j,"sent",sent);set(j,"total",total);save(this,j);getSystemService(NotificationManager.class).notify(NOTICE,notice(j));}
    private void checkStop()throws IOException{if(stopping||Thread.currentThread().isInterrupted())throw new InterruptedIOException("Пауза");if(token.isEmpty())throw new AuthException();}
    private static final class AuthException extends IOException{AuthException(){super("Сессия истекла. Войдите и нажмите «Продолжить»");}}
    private static final class Fatal extends IOException{Fatal(String m){super(m);}}
    private static String enc(String x)throws Exception{return URLEncoder.encode(x,"UTF-8");}
    private static String args(JSONObject j)throws Exception{return "?volume="+enc(j.getString("volume"))+"&path="+enc(j.getString("path"));}
    private HttpsURLConnection connect(String path,String method)throws Exception{
      checkStop();ConnectivityManager cm=getSystemService(ConnectivityManager.class);Network wifi=null;for(Network n:cm.getAllNetworks()){NetworkCapabilities cap=cm.getNetworkCapabilities(n);if(cap!=null&&cap.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)){wifi=n;break;}}
      if(wifi==null)throw new IOException("Wi-Fi недоступен");HttpsURLConnection x=(HttpsURLConnection)wifi.openConnection(new URL(BASE+path),java.net.Proxy.NO_PROXY);active=x;x.setInstanceFollowRedirects(false);x.setConnectTimeout(10000);x.setReadTimeout(path.startsWith("hash?")||path.endsWith("/commit")?600000:30000);x.setRequestMethod(method);x.setRequestProperty("Authorization","Bearer "+token);x.setRequestProperty("Accept-Encoding","identity");x.setUseCaches(false);return x;
    }
    private void close(HttpsURLConnection x){if(x!=null)x.disconnect();if(active==x)active=null;}
    private static byte[] readSmall(InputStream in)throws IOException{try(InputStream r=in;ByteArrayOutputStream b=new ByteArrayOutputStream()){byte[] a=new byte[4096];int n;while((n=r.read(a))!=-1){if(b.size()+n>65536)throw new IOException("Ответ слишком большой");b.write(a,0,n);}return b.toByteArray();}}
    private void code(int got,int want)throws IOException{if(got==401){token="";throw new AuthException();}if(got==want)return;if(got>=500&&got!=507||got==408||got==429||got==409)throw new IOException("HTTP "+got);throw new Fatal("HTTP "+got);}
    private JSONObject json(String path,String method,byte[] body,String offset)throws Exception{HttpsURLConnection x=connect(path,method);try{if(body!=null){x.setDoOutput(true);x.setRequestProperty("Content-Type",offset==null?"application/json":"application/octet-stream");if(offset!=null)x.setRequestProperty("Upload-Offset",offset);x.setFixedLengthStreamingMode(body.length);try(OutputStream o=x.getOutputStream()){o.write(body);}}int status=x.getResponseCode();code(status,200);return new JSONObject(new String(readSmall(x.getInputStream()),StandardCharsets.UTF_8));}finally{close(x);}}
    private JSONObject remote(JSONObject j)throws Exception{JSONObject h=json("hash"+args(j),"GET",null,null);if(!h.optString("sha256").matches("[0-9a-f]{64}")||h.optLong("size",-1)<0||h.optLong("size")>MAX)throw new Fatal("Некорректный размер или SHA-256");return h;}
    private static String hex(byte[] h){StringBuilder b=new StringBuilder();for(byte v:h)b.append(String.format(java.util.Locale.ROOT,"%02x",v&255));return b.toString();}
    private JSONObject digest(InputStream in)throws Exception{try(InputStream f=in){if(f==null)throw new IOException("Файл недоступен");MessageDigest md=MessageDigest.getInstance("SHA-256");byte[] b=new byte[65536];long n=0;int k;while((k=f.read(b))!=-1){checkStop();if(k==0)continue;md.update(b,0,k);n+=k;if(n>MAX)throw new Fatal("Размер превышает 20 ГиБ");}JSONObject h=new JSONObject();set(h,"size",n);set(h,"sha256",hex(md.digest()));return h;}}
    private static void skip(InputStream f,long n)throws IOException{while(n>0){long k=f.skip(n);if(k<=0){if(f.read()==-1)throw new EOFException("Исходный файл изменился");k=1;}n-=k;}}
    private void upload(JSONObject j)throws Exception{
      Uri uri=Uri.parse(j.getString("uri"));if(!j.has("source")){update(j,"running","Расчёт SHA-256",0,0);JSONObject h=digest(getContentResolver().openInputStream(uri));set(j,"source",h.getString("sha256"));set(j,"total",h.getLong("size"));save(this,j);}
      long total=j.getLong("total");JSONObject meta=new JSONObject();set(meta,"volume",j.getString("volume"));set(meta,"path",j.getString("path"));set(meta,"size",total);set(meta,"sha256",j.getString("source"));String id="uploads/"+j.getString("id");JSONObject s=json(id,"PUT",meta.toString().getBytes(StandardCharsets.UTF_8),null);long offset=s.getLong("offset");if(offset<0||offset>total||s.getLong("size")!=total||!s.getString("sha256").equals(j.getString("source")))throw new Fatal("Состояние сервера не соответствует файлу");
      if(!s.optBoolean("complete")){update(j,"running",offset>0?"Возобновление загрузки":"Загрузка",offset,total);
       try(InputStream f=getContentResolver().openInputStream(uri)){if(f==null)throw new IOException("Файл недоступен");skip(f,offset);byte[] buf=new byte[CHUNK];while(offset<total){checkStop();int len=(int)Math.min(CHUNK,total-offset),at=0;while(at<len){int n=f.read(buf,at,len-at);if(n<0)throw new Fatal("Исходный файл изменился");at+=n;}byte[] block=len==buf.length?buf:java.util.Arrays.copyOf(buf,len);s=json(id+"/chunk","POST",block,Long.toString(offset));long next=s.getLong("offset");if(next!=offset+len)throw new IOException("Некорректное смещение");offset=next;update(j,"running","Загрузка",offset,total);}}
       update(j,"running","Проверка SHA-256 на сервере",total,total);s=json(id+"/commit","POST",new byte[0],null);if(!s.optBoolean("complete"))throw new IOException("Сервер не подтвердил запись");}
      // Independent verification of the committed object, not simply echoing the supplied digest.
      JSONObject h=remote(j);if(h.getLong("size")!=total||!h.getString("sha256").equals(j.getString("source")))throw new Fatal("SHA-256 назначения не совпадает");set(j,"destination",h.getString("sha256"));
      // Successful transfer already verified. Cleanup failure must not invalidate it.
      HttpsURLConnection x=null;try{x=connect(id,"DELETE");x.getResponseCode();}catch(Exception ignored){}finally{close(x);}
    }
    private void download(JSONObject j)throws Exception{
      JSONObject h=remote(j);long total=h.getLong("size");String source=h.getString("sha256");if(j.has("source")&&(!source.equals(j.getString("source"))||total!=j.getLong("total")))throw new Fatal("Файл на накопителе изменился; отмените и запустите заново");set(j,"source",source);set(j,"total",total);save(this,j);
      File part=new File(getFilesDir(),"transfer-"+j.getString("id")+".part");long offset=part.exists()?part.length():0;if(offset>total)throw new Fatal("Повреждённая частичная копия");update(j,"running",offset>0?"Возобновление скачивания":"Скачивание",offset,total);
      if(offset<total){HttpsURLConnection x=connect("content"+args(j),"GET");try{if(offset>0)x.setRequestProperty("Range","bytes="+offset+"-");int c=x.getResponseCode();if(offset>0&&c==200)throw new Fatal("Сервер не поддерживает докачку Range");code(c,offset>0?206:200);if(offset>0&&! ("bytes "+offset+"-"+(total-1)+"/"+total).equals(x.getHeaderField("Content-Range")))throw new Fatal("Неверный Content-Range");try(InputStream f=x.getInputStream();RandomAccessFile out=new RandomAccessFile(part,"rw")){out.seek(offset);byte[] b=new byte[65536];long last=0;while(offset<total){checkStop();int n=f.read(b,0,(int)Math.min(b.length,total-offset));if(n<0)throw new EOFException("Передача прервана");if(n==0)continue;out.write(b,0,n);offset+=n;if(SystemClock.elapsedRealtime()-last>1000){out.getFD().sync();update(j,"running","Скачивание",offset,total);last=SystemClock.elapsedRealtime();}}out.getFD().sync();if(f.read()!=-1)throw new Fatal("Сервер прислал лишние данные");}}finally{close(x);}}
      else if(!part.exists()&&!part.createNewFile())throw new IOException("Нельзя создать файл");
      update(j,"running","Проверка SHA-256",total,total);JSONObject local=digest(new FileInputStream(part));if(local.getLong("size")!=total||!source.equals(local.getString("sha256")))throw new Fatal("SHA-256 не совпадает; отмените операцию и повторите");
      // Publish only verified bytes, keep MediaStore pending until reread and hash of final copy.
      Uri target=null;String prev=j.optString("publishUri");if(!prev.isEmpty()){target=Uri.parse(prev);try{JSONObject old=digest(getContentResolver().openInputStream(target));if(source.equals(old.getString("sha256"))&&old.getLong("size")==total){publish(target);set(j,"destination",source);part.delete();return;}}catch(Exception ignored){checkStop();}getContentResolver().delete(target,null,null);}
      ContentValues values=new ContentValues();values.put(MediaStore.MediaColumns.DISPLAY_NAME,j.getString("name"));values.put(MediaStore.MediaColumns.MIME_TYPE,"application/octet-stream");values.put(MediaStore.MediaColumns.RELATIVE_PATH,"Download/WEXUS");values.put(MediaStore.MediaColumns.IS_PENDING,1);target=getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,values);if(target==null)throw new IOException("Не удалось создать файл");set(j,"publishUri",target.toString());save(this,j);
      try(InputStream f=new FileInputStream(part);OutputStream o=getContentResolver().openOutputStream(target,"w")){if(o==null)throw new IOException("Не удалось открыть файл");byte[] b=new byte[65536];int n;while((n=f.read(b))!=-1){checkStop();o.write(b,0,n);}}
      JSONObject actual=digest(getContentResolver().openInputStream(target));if(actual.getLong("size")!=total||!source.equals(actual.getString("sha256")))throw new Fatal("SHA-256 сохранённой копии не совпадает");publish(target);set(j,"destination",actual.getString("sha256"));part.delete();
    }
    private void publish(Uri u)throws IOException{ContentValues v=new ContentValues();v.put(MediaStore.MediaColumns.IS_PENDING,0);if(getContentResolver().update(u,v,null,null)<1)throw new IOException("Не удалось опубликовать файл");}
    private void work(JSONObject j){long started=SystemClock.elapsedRealtime();try{int failures=0;while(true){try{checkStop();if("upload".equals(j.getString("direction")))upload(j);else download(j);set(j,"duration",SystemClock.elapsedRealtime()-started);update(j,"done","SHA-256 совпадает",j.optLong("total"),j.optLong("total"));if("upload".equals(j.optString("direction")))try{getContentResolver().releasePersistableUriPermission(Uri.parse(j.optString("uri")),Intent.FLAG_GRANT_READ_URI_PERMISSION);}catch(Exception ignored){}break;}catch(AuthException e){update(j,"auth",e.getMessage(),j.optLong("sent"),j.optLong("total"));break;}catch(Fatal|SSLException e){update(j,"paused",e.getMessage(),j.optLong("sent"),j.optLong("total"));break;}catch(Exception e){if(stopping){update(j,"paused","Приостановлено",j.optLong("sent"),j.optLong("total"));break;}if(++failures>12){update(j,"paused","Ожидание сети. Нажмите «Продолжить»",j.optLong("sent"),j.optLong("total"));break;}update(j,"waiting","Ожидание Wi-Fi: "+e.getMessage(),j.optLong("sent"),j.optLong("total"));for(int i=0;i<5&&!stopping;i++)Thread.sleep(1000);}}}catch(Exception e){try{update(j,"paused",e.getMessage(),j.optLong("sent"),j.optLong("total"));}catch(Exception ignored){}}finally{running=false;stopForeground(STOP_FOREGROUND_REMOVE);stopSelf();}}
    @Override public void onTimeout(int startId,int fgsType){stopping=true;HttpsURLConnection x=active;if(x!=null)x.disconnect();if(worker!=null)worker.interrupt();stopSelf();}
    @Override public void onDestroy(){stopping=true;HttpsURLConnection x=active;if(x!=null)x.disconnect();if(worker!=null&&worker.isAlive())worker.interrupt();if(wake!=null&&wake.isHeld())wake.release();starting=false;super.onDestroy();}
}
