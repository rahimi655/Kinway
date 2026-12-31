package app.kinway;
import android.app.*;
import android.content.*;
import android.os.*;
import android.webkit.*;
import android.view.*;
import org.json.*;
import java.net.URL;
import javax.net.ssl.HttpsURLConnection;
import java.util.concurrent.*;
import java.io.*;
import java.nio.charset.StandardCharsets;

public class Main extends Activity {
    static final ExecutorService io=Executors.newSingleThreadExecutor();
    static SharedPreferences prefs(Context c){return c.getSharedPreferences("device",0);}
    static JSONObject call(Context c, JSONObject data)throws Exception{
        SharedPreferences p=prefs(c);
        String action=data.getString("action");
        boolean setup=action.equals("create")||action.equals("join");
        boolean probe=action.equals("capabilities");
        String host=(setup||probe)?data.getString("host").trim():p.getString("host","");
        if(!host.matches("https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?"))throw new IOException();
        if(!setup&&!probe)data.put("token",p.getString("token",""));
        HttpsURLConnection h=(HttpsURLConnection)new URL(host+"/api").openConnection();
        try{
            h.setInstanceFollowRedirects(false);
            h.setConnectTimeout(8000);h.setReadTimeout(10000);
            h.setRequestProperty("Content-Type","application/json");
            h.setDoOutput(true);
            try(OutputStream o=h.getOutputStream()){o.write(data.toString().getBytes(StandardCharsets.UTF_8));}
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            try(InputStream in=h.getInputStream()){
                byte[] b=new byte[8192];int n;
                while((n=in.read(b))!=-1){out.write(b,0,n);if(out.size()>4000000)throw new IOException();}
            }
            JSONObject r=new JSONObject(out.toString("UTF-8"));
            if(setup&&!r.has("error")){
                p.edit().clear().putString("host",host).putString("token",r.getString("token")).putString("me",r.getString("me")).commit();
                r.remove("token");
            }
            if(((action.equals("leave")||action.equals("cancel"))&&!r.has("error"))||"Access revoked".equals(r.optString("error"))){
                p.edit().clear().commit();c.stopService(new Intent(c,Share.class));
            }
            if(action.equals("state")&&!r.has("error")){
                p.edit().putBoolean("approved",r.optBoolean("approvalRequired")&&!r.optBoolean("pending")).apply();
            }
            return r;
        }finally{h.disconnect();}
    }
    WebView web;
    final String origin="https://kinway.invalid/";
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        web=new WebView(this);
        web.setOnApplyWindowInsetsListener((v,i)->{
            v.setPadding(i.getSystemWindowInsetLeft(),i.getSystemWindowInsetTop(),i.getSystemWindowInsetRight(),i.getSystemWindowInsetBottom());return i.consumeSystemWindowInsets();
        });
        setContentView(web);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setUserAgentString("Kinway/0.3 (app.kinway) "+web.getSettings().getUserAgentString());
        web.setWebChromeClient(new WebChromeClient());
        web.setWebViewClient(new WebViewClient(){
            public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest req){return true;}
            public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest req){
                String url=req.getUrl().toString();
                if(url.startsWith("https://tile.openstreetmap.org/"))return null;
                try{if(url.equals(origin))return new WebResourceResponse("text/html","utf-8",getAssets().open("index.html"));}catch(Exception ignored){}
                return new WebResourceResponse("text/plain","utf-8",null);
            }
        });
        web.addJavascriptInterface(new Bridge(),"Device");
        web.loadUrl(origin);
    }
    public class Bridge {
        @JavascriptInterface public boolean connected(){return prefs(Main.this).contains("token");}
        @JavascriptInterface public boolean active(){return Share.running;}
        @JavascriptInterface public void start(){
            runOnUiThread(()->{
                String[] permissions=Build.VERSION.SDK_INT>=33?new String[]{"android.permission.ACCESS_COARSE_LOCATION","android.permission.ACCESS_FINE_LOCATION","android.permission.POST_NOTIFICATIONS"}:new String[]{"android.permission.ACCESS_COARSE_LOCATION","android.permission.ACCESS_FINE_LOCATION"};
                requestPermissions(permissions,7);
            });
        }
        @JavascriptInterface public void send(int id,String body){
            io.execute(()->{
                String result;
                try{
                    JSONObject d=new JSONObject(body);
                    String a=d.getString("action");
                    if(a.equals("pause")||a.equals("erase")||a.equals("leave")){
                        Share.running=false;
                        stopService(new Intent(Main.this,Share.class));
                    }
                    result=call(Main.this,d).toString();
                }catch(Exception e){result="{\"error\":\"Could not sync. Check the HTTPS server and retry.\"}";}
                String js="receive("+id+","+JSONObject.quote(result)+")";
                runOnUiThread(()->{if(!isDestroyed())web.evaluateJavascript(js,null);});
            });
        }
    }
    public void onRequestPermissionsResult(int code,String[] names,int[] results){
        super.onRequestPermissionsResult(code,names,results);
        if(code!=7)return;
        if(checkSelfPermission("android.permission.ACCESS_COARSE_LOCATION")==0&&getSystemService(NotificationManager.class).areNotificationsEnabled()&&prefs(this).contains("token")&&prefs(this).getBoolean("approved",false)){
            startForegroundService(new Intent(this,Share.class));
        }else android.widget.Toast.makeText(this,"Allow location and notifications to share",1).show();
    }
    protected void onDestroy(){web.destroy();super.onDestroy();}
}
