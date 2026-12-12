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
    private static final String PAGE = "http://192.168.50.1/__wexus_app/index.html";
    private static final int PICK = 900;
    private ValueCallback<Uri[]> callback;
    @Override public void onCreate(Bundle state) {
        Log.i("WEXUS", "Activity startup 1.0.2");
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
        if(request==PICK && callback!=null) { ValueCallback<Uri[]> cb=callback;callback=null; cb.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result,data)); }
    }
    public static final class Storage {
        private final ContentResolver resolver; private Uri uri; private OutputStream out;
        Storage(ContentResolver resolver) { this.resolver=resolver; }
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
        @JavascriptInterface public synchronized void finish() throws IOException { if(out==null||uri==null)throw new IOException("No active download");out.close();out=null;ContentValues v=new ContentValues();v.put(MediaStore.MediaColumns.IS_PENDING,0);if(resolver.update(uri,v,null,null)<1)throw new IOException("Cannot publish download");uri=null; }
        @JavascriptInterface public synchronized void abort() { try{if(out!=null)out.close();}catch(IOException ignored){}finally{out=null;}if(uri!=null){try{resolver.delete(uri,null,null);}finally{uri=null;}} }
    }
}
