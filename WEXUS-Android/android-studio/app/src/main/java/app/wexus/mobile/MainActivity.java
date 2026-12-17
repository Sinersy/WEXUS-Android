package app.wexus.mobile;

import android.app.Activity;
import android.content.*;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.view.WindowInsets;
import android.webkit.*;
import android.widget.*;
import android.util.Base64;
import android.util.Log;
import java.io.*;
import java.util.zip.*;

public class MainActivity extends Activity {
    private static final String PAGE = "https://192.168.50.1/__wexus_app/index.html";
    private static final int PICK = 900;
    private ValueCallback<Uri[]> callback;
    private static final int PICK_TRANSFER=901;
    private static final int PICK_HASH=903;
    private volatile String hashResult="{\"state\":\"idle\"}";
    private volatile boolean hashBusy=false;
    private void hashState(String state,String error){try{hashResult=new org.json.JSONObject().put("state",state).put("error",error).toString();}catch(Exception ignored){}}
    public final class HashBridge {
      @JavascriptInterface public synchronized String pick(){
        if(hashBusy)return "Проверка уже выполняется";
        hashBusy=true;hashState("waiting", "");
        runOnUiThread(()->{try{Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);i.setType("*/*");i.addCategory(Intent.CATEGORY_OPENABLE);i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);startActivityForResult(i,PICK_HASH);}catch(Exception e){hashState("error",e.toString());hashBusy=false;}});
        return "";
      }
      @JavascriptInterface public String status(){return hashResult;}
      @JavascriptInterface public void copy(String value){if(value!=null&&value.matches("[0-9a-f]{64}"))runOnUiThread(()->{android.content.ClipboardManager c=(android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE);c.setPrimaryClip(ClipData.newPlainText("SHA-256",value));});}
    }
    private volatile String pickerState="idle", pickerError="", pickerId="";
    private String selectedVolume, selectedDir;
    private void requestNotificationPermission(){if(android.os.Build.VERSION.SDK_INT>=33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED)requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},902);}
    public final class TransferBridge {
      @JavascriptInterface public void token(String value){TransferService.token=value!=null&&value.matches("[-_A-Za-z0-9]{43}")?value:"";}
      @JavascriptInterface public String status(){org.json.JSONObject j=TransferService.status(MainActivity.this);try{j.put("running",TransferService.running||TransferService.starting);}catch(Exception ignored){}return j.toString();}
      @JavascriptInterface public String pick(String volume,String dir){if(TransferService.running||TransferService.starting||TransferService.pending(TransferService.status(MainActivity.this)))return "Сначала завершите предыдущую операцию";pickerState="waiting";pickerError="";pickerId="";selectedVolume=volume;selectedDir=dir;runOnUiThread(()->{try{Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);i.setType("*/*");i.addCategory(Intent.CATEGORY_OPENABLE);i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);startActivityForResult(i,PICK_TRANSFER);}catch(Exception e){pickerError=e.toString();pickerState="error";}});return "";}
      @JavascriptInterface public String pickStatus(){try{return new org.json.JSONObject().put("state",pickerState).put("error",pickerError).put("id",pickerId).toString();}catch(Exception e){return "{}";}}
      @JavascriptInterface public String download(String volume,String path){try{String name=path.substring(path.lastIndexOf('/')+1);String id=TransferService.create(MainActivity.this,"download",volume,path,name,null);TransferService.launch(MainActivity.this);runOnUiThread(()->requestNotificationPermission());return id;}catch(Exception e){return "error:"+e.getMessage();}}
      @JavascriptInterface public String resume(){try{TransferService.launch(MainActivity.this);runOnUiThread(()->requestNotificationPermission());return "";}catch(Exception e){return e.getMessage();}}
      @JavascriptInterface public void pause(){if(TransferService.running)startService(new Intent(MainActivity.this,TransferService.class).setAction("pause"));}
      @JavascriptInterface public String discard(){try{TransferService.discard(MainActivity.this);return "";}catch(Exception e){return e.getMessage();}}
    }
    @Override public void onCreate(Bundle state) {
        Log.i("WEXUS", "Activity startup 1.2.0");
        super.onCreate(state);
        try {
            getWindow().setStatusBarColor(0xff0b1014);
            getWindow().setNavigationBarColor(0xff0b1014);
            FrameLayout frame = new FrameLayout(this);
            frame.setBackgroundColor(0xff0b1014);
            frame.setOnApplyWindowInsetsListener((view, insets) -> {
                if (android.os.Build.VERSION.SDK_INT >= 30) {
                    android.graphics.Insets i = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                    view.setPadding(i.left,i.top,i.right,i.bottom);
                    return WindowInsets.CONSUMED;
                }
                view.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(), insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
                return insets.consumeSystemWindowInsets();
            });
            Log.i("WEXUS", "Creating WebView");
            WebView web = new WebView(this);
            WebSettings settings = web.getSettings();
            settings.setJavaScriptEnabled(true);
            settings.setDomStorageEnabled(true);
            settings.setAllowContentAccess(true);
            settings.setAllowFileAccess(false);
            settings.setAllowFileAccessFromFileURLs(false);
            settings.setAllowUniversalAccessFromFileURLs(false);
            web.setWebViewClient(new WebViewClient() {
                @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                    if (r.isForMainFrame() && PAGE.equals(r.getUrl().toString())) {
                        try { return new WebResourceResponse("text/html", "UTF-8", getAssets().open("bundled.html")); }
                        catch (IOException e) { Log.e("WEXUS", "Assets", e); return new WebResourceResponse("text/plain", "UTF-8", new ByteArrayInputStream("Could not load WEXUS assets".getBytes(java.nio.charset.StandardCharsets.UTF_8))); }
                    }
                    return super.shouldInterceptRequest(v,r);
                }
                @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail detail) {
                    Log.e("WEXUS", "WebView renderer exited; crashed=" + detail.didCrash());
                    if (v.getParent() instanceof android.view.ViewGroup) ((android.view.ViewGroup)v.getParent()).removeView(v);
                    v.destroy();
                    TextView message = new TextView(MainActivity.this);
                    message.setTextColor(0xffedf5f5);
                    message.setBackgroundColor(0xff0b1014);
                    message.setPadding(32,64,32,32);
                    message.setText("WEXUS: ошибка процесса WebView. Перезапустите приложение.\nПодробности: Android Logcat, тег WEXUS.");
                    setContentView(message);
                    return true;
                }
                @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return true; }
                @Override public boolean shouldOverrideUrlLoading(WebView v, String url) { return true; }
            });
            web.setWebChromeClient(new WebChromeClient() {
                @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams params) {
                    if (callback != null) callback.onReceiveValue(null);
                    callback = cb;
                    try { startActivityForResult(params.createIntent(),PICK); }
                    catch (ActivityNotFoundException e) { callback=null; cb.onReceiveValue(null); }
                    return true;
                }
            });
            web.addJavascriptInterface(new Storage(getContentResolver()),"WexusStorage");
            web.addJavascriptInterface(new TransferBridge(),"WexusTransfer");
            web.addJavascriptInterface(new HashBridge(),"WexusHash");
            frame.addView(web, new FrameLayout.LayoutParams(-1,-1));
            setContentView(frame); frame.requestApplyInsets();
            Log.i("WEXUS", "Loading bundled interface");
            web.loadUrl(PAGE);
        } catch (Throwable t) {
            Log.e("WEXUS", "Startup", t);
            TextView view=new TextView(this); view.setTextColor(0xffedf5f5); view.setBackgroundColor(0xff0b1014);
            view.setPadding(32,64,32,32); view.setText("WEXUS startup error\n\n"+Log.getStackTraceString(t));
            ScrollView scroll=new ScrollView(this); scroll.addView(view);setContentView(scroll);
        }
    }
    @Override protected void onActivityResult(int request,int result,Intent data) {
        super.onActivityResult(request,result,data);
        if(request==PICK_HASH){
            if(result!=RESULT_OK||data==null||data.getData()==null){hashState("cancelled", "");hashBusy=false;return;}
            final Uri file=data.getData();hashState("running", "");
            new Thread(()->{try{
                String name="Файл";
                try(android.database.Cursor c=getContentResolver().query(file,new String[]{android.provider.OpenableColumns.DISPLAY_NAME},null,null,null)){if(c!=null&&c.moveToFirst()&&!c.isNull(0))name=c.getString(0);}
                FileDigest.Result h=FileDigest.compute(getContentResolver().openInputStream(file));
                hashResult=new org.json.JSONObject().put("state","ready").put("name",name).put("sha256",h.hex).put("size",h.size).put("duration",h.durationMs).toString();
            }catch(Exception e){hashState("error",e.toString());}finally{hashBusy=false;}},"wexus-sha256").start();return;
        }
        if(request==PICK_TRANSFER){if(result!=RESULT_OK||data==null||data.getData()==null){pickerState="cancelled";return;}try{Uri uri=data.getData();getContentResolver().takePersistableUriPermission(uri,Intent.FLAG_GRANT_READ_URI_PERMISSION);String name="file";try(android.database.Cursor c=getContentResolver().query(uri,new String[]{android.provider.OpenableColumns.DISPLAY_NAME},null,null,null)){if(c!=null&&c.moveToFirst())name=c.getString(0);}String path=selectedDir==null||selectedDir.isEmpty()?name:selectedDir+"/"+name;pickerId=TransferService.create(this,"upload",selectedVolume,path,name,uri);TransferService.launch(this);pickerState="ready";requestNotificationPermission();}catch(Exception e){pickerError=e.toString();pickerState="error";}return;}
        if(request==PICK && callback!=null) { ValueCallback<Uri[]> cb=callback;callback=null; cb.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result,data)); }
    }
    public static final class Storage {
        private final ContentResolver resolver; private Uri uri; private OutputStream out; private java.security.MessageDigest md;
        Storage(ContentResolver resolver) { this.resolver=resolver; }
        @JavascriptInterface public synchronized void hashStart() throws Exception {md=java.security.MessageDigest.getInstance("SHA-256");}
        @JavascriptInterface public synchronized void hashChunk(String data){md.update(Base64.decode(data,Base64.DEFAULT));}
        @JavascriptInterface public synchronized String hashEnd(){return Base64.encodeToString(md.digest(),Base64.NO_WRAP);}
        @JavascriptInterface public synchronized String pendingHash() throws Exception {if(out!=null){out.close();out=null;}java.security.MessageDigest h=java.security.MessageDigest.getInstance("SHA-256");try(InputStream in=resolver.openInputStream(uri)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)h.update(b,0,n);}return Base64.encodeToString(h.digest(),Base64.NO_WRAP);}
        @JavascriptInterface public synchronized void begin(String name,boolean zip) throws IOException {
            if(uri!=null) throw new IllegalStateException("Another download is active");
            if(name==null || name.isEmpty() || name.contains("/") || name.contains("\\") || name.equals(".") || name.equals("..")) throw new IllegalArgumentException("Invalid file name");
            ContentValues values=new ContentValues();values.put(MediaStore.MediaColumns.DISPLAY_NAME,name);values.put(MediaStore.MediaColumns.MIME_TYPE,zip?"application/zip":"application/octet-stream");values.put(MediaStore.MediaColumns.RELATIVE_PATH,"Download/WEXUS");values.put(MediaStore.MediaColumns.IS_PENDING,1);
            uri=resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,values);if(uri==null) throw new IOException("Cannot create download");
            try { out=resolver.openOutputStream(uri);if(out==null) throw new IOException("Cannot open download");if(zip)out=new ZipOutputStream(out); }
            catch(IOException | RuntimeException e) {abort();throw e;}
        }
        @JavascriptInterface public synchronized void write(String data) throws IOException { if(out==null)throw new IOException("No active download");out.write(Base64.decode(data,Base64.DEFAULT)); }
        @JavascriptInterface public synchronized void entry(String name) throws IOException { ((ZipOutputStream)out).putNextEntry(new ZipEntry(name)); }
        @JavascriptInterface public synchronized void closeEntry() throws IOException { ((ZipOutputStream)out).closeEntry(); }
        @JavascriptInterface public synchronized void finish() throws IOException { if(uri==null)throw new IOException("No active download");if(out!=null){out.close();out=null;}ContentValues v=new ContentValues();v.put(MediaStore.MediaColumns.IS_PENDING,0);if(resolver.update(uri,v,null,null)<1)throw new IOException("Cannot publish download");uri=null; }
        @JavascriptInterface public synchronized void abort() { try{if(out!=null)out.close();}catch(IOException ignored){}finally{out=null;}if(uri!=null){try{resolver.delete(uri,null,null);}finally{uri=null;}} }
    }
}
