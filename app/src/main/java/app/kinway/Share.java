package app.kinway;
import android.app.*;
import android.content.*;
import android.location.*;
import android.os.*;
import org.json.*;
import java.util.concurrent.atomic.AtomicBoolean;

public class Share extends Service implements LocationListener {
    static volatile boolean running;
    final Handler timer=new Handler(Looper.getMainLooper());
    final AtomicBoolean busy=new AtomicBoolean();
    LocationManager gps;
    NotificationManager notices;
    volatile Location last;
    volatile boolean closed;
    long sent, movingUntil, nextLookup;
    volatile long nextPoll;
    volatile int interval=4000;
    Location lastLookup;
    volatile AddressResult address;
    final java.util.concurrent.ExecutorService lookup=java.util.concurrent.Executors.newSingleThreadExecutor();
    final AtomicBoolean looking=new AtomicBoolean();
    static final class AddressResult {
        final Location position;
        final Address value;
        AddressResult(Location p,Address a){position=p;value=a;}
    }
    void resolve(Location fix){
        long time=SystemClock.elapsedRealtime();
        if(time<nextLookup||fix.getAccuracy()>100||!Geocoder.isPresent()||
            (lastLookup!=null&&lastLookup.distanceTo(fix)<40)||!looking.compareAndSet(false,true))return;
        nextLookup=time+15000;
        lookup.execute(()->{
            try{
                java.util.List<Address> list=new Geocoder(getApplicationContext()).getFromLocation(fix.getLatitude(),fix.getLongitude(),1);
                if(!closed&&list!=null&&!list.isEmpty()){
                    address=new AddressResult(fix,list.get(0));
                    timer.post(()->lastLookup=fix);
                }
            }catch(Exception ignored){}finally{looking.set(false);}
        });
    }
    int subscribe(int ms){
        interval=ms;
        int count=0;
        for(String provider:new String[]{"gps","network"})if(gps.getAllProviders().contains(provider)){
            try{gps.requestLocationUpdates(provider,ms,0,this);count++;}catch(SecurityException ignored){}
        }
        return count;
    }
    double speed(Location l){
        return l.hasSpeed()&&l.getAccuracy()<=50&&(!l.hasSpeedAccuracy()||l.getSpeedAccuracyMetersPerSecond()<=3)?l.getSpeed()*2.236936:-1;
    }
    JSONObject sample(Location l)throws Exception{
        double mph=speed(l);
        JSONObject d=new JSONObject().put("action","fix").put("lat",l.getLatitude()).put("lon",l.getLongitude())
            .put("accuracy",l.getAccuracy()).put("speed",mph<0?JSONObject.NULL:Double.valueOf(mph))
            .put("age",(SystemClock.elapsedRealtimeNanos()-l.getElapsedRealtimeNanos())/1000000000L)
            .put("battery",Math.max(-1,getSystemService(BatteryManager.class).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)));
        if(mph>=3&&l.hasBearing()&&(!l.hasBearingAccuracy()||l.getBearingAccuracyDegrees()<=30))
            d.put("bearing",l.getBearing());
        AddressResult a=address;
        if(a!=null&&a.position.distanceTo(l)<750){
            if(a.position.distanceTo(l)<80)d.put("street",a.value.getThoroughfare());
            d.put("city",a.value.getLocality());
            d.put("region",a.value.getAdminArea());
        }
        return d;
    }
    public IBinder onBind(Intent i){return null;}
    Notification.Builder notice(String channel,String title,String msg){
        return new Notification.Builder(this,channel).setSmallIcon(R.drawable.pin).setContentTitle(title).setContentText(msg)
            .setVisibility(Notification.VISIBILITY_PRIVATE).setContentIntent(PendingIntent.getActivity(this,1,new Intent(this,Main.class),PendingIntent.FLAG_IMMUTABLE));
    }
    public int onStartCommand(Intent i,int flags,int id){
        if(i!=null&&"stop".equals(i.getAction())){
            running=false;
            Main.io.execute(()->{try{Main.call(this,new JSONObject().put("action","pause"));}catch(Exception ignored){
                new Handler(Looper.getMainLooper()).post(()->android.widget.Toast.makeText(this,"Stopped locally. Clear last position in Kinway when online.",1).show());
            }});
            stopSelf();return START_NOT_STICKY;
        }
        if(running)return START_NOT_STICKY;
        notices=getSystemService(NotificationManager.class);
        notices.createNotificationChannel(new NotificationChannel("sharing","Location sharing",NotificationManager.IMPORTANCE_LOW));
        notices.createNotificationChannel(new NotificationChannel("alerts","Circle alerts",NotificationManager.IMPORTANCE_HIGH));
        PendingIntent stop=PendingIntent.getService(this,2,new Intent(this,Share.class).setAction("stop"),PendingIntent.FLAG_IMMUTABLE);
        try{
            startForeground(1,notice("sharing","Kinway · Sharing enabled","Open to check your last update").setOngoing(true).addAction(R.drawable.pin,"Pause",stop).build());
            gps=getSystemService(LocationManager.class);
            int count=subscribe(4000);
            if(count==0){stopSelf();return START_NOT_STICKY;}
            running=true;tick.run();
        }catch(RuntimeException e){stopSelf();}
        return START_NOT_STICKY;
    }
    final Runnable tick=new Runnable(){
        public void run(){
            if(!running||closed)return;
            timer.postDelayed(this,1000);
            if(!busy.compareAndSet(false,true))return;
            Main.io.execute(()->{
                try{
                    if(closed||!running)return;
                    Location l=last;
                    if(l!=null&&(sent==0||l.getElapsedRealtimeNanos()-sent>=3000000000L)&&sent!=l.getElapsedRealtimeNanos()&&SystemClock.elapsedRealtimeNanos()-l.getElapsedRealtimeNanos()<60000000000L){
                        JSONObject r=Main.call(Share.this,sample(l));
                        if(!r.has("error"))sent=l.getElapsedRealtimeNanos();
                    }
                    if(closed||!running)return;
                    if(SystemClock.elapsedRealtime()<nextPoll)return;
                    nextPoll=SystemClock.elapsedRealtime()+5000;
                    SharedPreferences p=Main.prefs(Share.this);
                    JSONArray events=Main.call(Share.this,new JSONObject().put("action","state")).getJSONArray("events");
                    long cursor=p.getLong("cursor",-1),top=Math.max(0,cursor);
                    for(int j=events.length()-1;j>=0;j--){
                        JSONObject e=events.getJSONObject(j);
                        long seq=e.getLong("id");top=Math.max(seq,top);
                        if(cursor>=0&&seq>cursor&&(!e.getString("member").equals(p.getString("me",""))||"speed".equals(e.getString("kind"))))
                            notices.notify(2+(int)(seq%500),notice("alerts",e.getString("kind").equals("sos")?"Kinway · SOS":"Kinway",e.getString("msg")).setAutoCancel(true).build());
                    }
                    p.edit().putLong("cursor",top).apply();
                }catch(Exception ignored){}finally{busy.set(false);}
            });
        }
    };
    public void onLocationChanged(Location l){
        if(closed||!running||!l.hasAccuracy())return;
        long time=SystemClock.elapsedRealtime();
        if(Math.abs(time-l.getElapsedRealtimeNanos()/1000000)>15000)return;
        Location prior=last;
        if(prior!=null){
            long gap=(l.getElapsedRealtimeNanos()-prior.getElapsedRealtimeNanos())/1000000;
            if(gap<=0||(gap<8000&&l.getAccuracy()>prior.getAccuracy()+15))return;
            if(gap<3000&&prior.hasSpeed()&&!l.hasSpeed())return;
            if(prior.distanceTo(l)>Math.max(35,prior.getAccuracy()+l.getAccuracy()))movingUntil=time+45000;
        }
        last=l;
        if(speed(l)>=5)movingUntil=time+45000;
        int cadence=time<movingUntil||prior==null?4000:30000;
        if(cadence!=interval)subscribe(cadence);
        resolve(l);
    }
    public void onProviderEnabled(String s){}
    public void onProviderDisabled(String s){}
    public void onStatusChanged(String s,int status,Bundle b){}
    public void onDestroy(){closed=true;lookup.shutdownNow();running=false;timer.removeCallbacksAndMessages(null);if(gps!=null)gps.removeUpdates(this);super.onDestroy();}
}
