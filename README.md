# Kinway 0.3 · Private circles without accounts

No email, phone number, Google sign-in or password is required. A private circle is separate from other circles on the same server. The server issues each installation a random access key and stores its digest. One installation holds one membership at a time. Keep your device locked. Server operators can still read stored data. This is access control, not end-to-end encryption.

1. Update the private Python server and all Android clients together. The server creates the requests table on startup and retains existing members. Review existing members and remove anyone who should no longer have access. The new client checks for approval support before enrollment.
2. Owner opens Circle and creates a single-use invitation. Send the server address and invite to the intended person privately. The invite expires after 15 minutes. Revoking an unused invite does not cancel submitted requests.
3. Applicant enters the server address, a display name and the invite, then selects Request to join. Only the applicant sees the six-digit verification code. The owner should get it in person or through a separate trusted channel. Display names can be copied.
4. Owner opens Circle, taps Refresh circle, enters the code and selects Approve. Deny unknown requests. Pending users can only check their own request or cancel. A request expires in 15 minutes. Denial, cancellation and expiry require a new invitation.
5. The waiting screen checks automatically while open. Approval grants access to shared locations, places, messages and up to 30 days of retained history. Location sharing remains off until the new member enables it. Removing a member stops further server access. It cannot recall previously seen or copied information.
6. There is no account recovery. Before changing phones, have the new phone approved and plan ownership transfer. On owner departure ownership passes to the oldest remaining member and outstanding invites and requests are cleared. Losing the sole owner's device can require creating a new circle.

Try the demo in Circle with the simulated applicant Sam and code 123456. Real requests have random codes. The server must be running for live approvals.

## Driving updates

**Start with the demo.** Open the included HTML in a browser and select Explore a sample circle. Ahmad’s simulated driving card shows 67 mph, an estimated 65 mph limit, direction, street, city, state, battery and sample age. Tap Find to switch members. The streets, limits and readings in the demo are examples only.

**Upgrade both the server and Android app.** Stop the old server, back up the private database, then launch this version using the same working directory and KIN_DB setting. The schema adds a peak column on startup. For testing, use the same signing key as the previous installation. See the APK workflow and private server instructions below.

## Enable mapped road limits

The server reads a local road index. No customer coordinates are sent to a commercial routing API. From the server directory, install the optional importer in a virtual environment, then import a current regional OpenStreetMap extract covering your routes. For Texas, see https://download.geofabrik.de/north-america/us/texas.html. The extract is separate and can be large. Allow sufficient RAM and disk or use a smaller local extract.

    python3 -m venv .venv
    .venv/bin/python -m pip install osmium
    .venv/bin/python roads.py /path/to/texas-latest.osm.pbf

On Windows use .venv\Scripts\python.exe. For small uncompressed .osm XML extracts, Python alone is sufficient with SQLite RTree enabled.

    python3 roads.py /path/to/local.osm

Run the importer and server from the same directory or set KIN_ROADS to the same absolute roads.db path for both. Reimport refreshed data periodically. A completed import replaces the index. After a failed import remove only the abandoned .building file before retrying. Keep OSM attribution and comply with ODbL when redistributing the derived database. See https://www.openstreetmap.org/copyright.

## Reading the driving card

- Tap Find to follow a person. Android requests fixes every four seconds in motion, dropping to 30 seconds after motion subsides. Departure detection can therefore take 30 seconds or longer. The map checks for new readings every four seconds while visible. Network latency, power management and GPS quality affect timing. Speed comes from the phone and applies to anyone carrying it, including passengers. Likely driving is a speed heuristic starting at 10 mph. It cannot distinguish driving from riding a bicycle or train.
- Android Geocoder may send coordinates to the device provider. It supplies locality and state when available, and a street fallback near the lookup point. Locality can lag near boundaries. The server prioritizes matching local road geometry using distance, travel heading and one-way tags. Unknown heading, speed and limits are explicitly marked. Without an index, speed, direction and available geocoder labels still work. Speeding alerts require indexed numeric limits.
- Numeric OSM limits without units are converted from km/h. Explicit mph and directional tags are supported. Ambiguous matches, poor accuracy, missing values and recognized conditional or variable limits suppress the estimate. Road matching is approximate. Parallel lanes, ramps, bridges, changed signs, school zones and vehicle-specific restrictions can yield wrong limits. This is a general passenger-vehicle estimate. Always follow posted signs. Never operate the app while driving.
- A fresh reading at least 1 mph over the mapped limit shows a warning. Two consecutive qualifying samples on the same named road and limit within 15 seconds trigger a circle event with a two-minute cooldown per member. The phone checks for notifications every five seconds during sharing. Peak speed uses the highest received reading in each 60-second history bucket. Alerts and readings can be wrong, delayed or missing.
- Before field testing, run the included synthetic tests. Then have a passenger compare readings with known signs at safe legal speeds, verify no-limit areas, heading changes, stopping, connectivity loss, and both phones' alerts. Use simulated fixes for speeding cases. Android compilation, device delivery, real map coverage and the optional PBF import require independent verification.

# Kinway · Android prototype

All included features are free. No subscriptions, ads, analytics SDK, billing code or commercial map key. This is an early private testing project. One circle per installation. Use synthetic data until the deployment and device behavior have been reviewed.

## Try it immediately

Open app/src/main/assets/index.html in a modern browser and choose **Explore a sample circle**. The demo runs locally with simulated people, streets, positions and alerts. Select Circle → Exit demo to reset. Live mode uses the Android bridge.

## Build an APK

1. Put the contents of this folder at the root of a private GitHub repository, including .github/workflows/build.yml. Enable Actions. A push triggers the Kinway workflow. You can also run it under Actions → Kinway → Run workflow.
2. After a successful build, download the Kinway-debug artifact from the run, extract it and install app-debug.apk on your test phones. Use the same build on both. A new runner can generate a different debug key, requiring uninstall and rejoining. Keep a stable signing key for long-term use.
3. Alternatively install JDK 17, Android SDK platform 35 and build tools 35.0.0, set ANDROID_HOME, and run Gradle 8.11.1 from this folder with `gradle :app:assembleDebug`. Output is app/build/outputs/apk/debug/app-debug.apk. No Gradle wrapper binary is bundled. Use Android 8 or newer with an updated System WebView.

## Private server setup

Use a separate test host with Python 3.11+, SQLite with JSON support and a trusted HTTPS reverse proxy. No Python packages are required. Run as an unprivileged user in a private writable directory. The database is created in the working directory.

    cd server
    umask 077
    python3 server.py

The server listens only on 127.0.0.1 port 8787. For testing, route your private HTTPS hostname to that endpoint. For example, on a host with Caddy and an appropriate DNS record and certificate, substitute your hostname in this Caddyfile.

    family.example.org {
        reverse_proxy /api 127.0.0.1:8787
    }

Restrict access to your test devices via a private network or firewall. Keep port 8787 local. Do not expose the prototype to the public internet. Anyone with access to this endpoint can create circles. Before public use add registration abuse controls, request limits, a production HTTP server, monitoring without location logs, secure account recovery, encrypted storage and backup expiry, and an independent security and privacy review. Keep the server running for sync and cleanup. Hosting, DNS, mobile data and build services may cost money.

## Two-phone acceptance test

1. Phone A enters the HTTPS origin without a path, chooses a name and creates a circle. In Circle, create an invite. Send the address and code privately. Phone B submits a request within 15 minutes. Verify Phone B cannot see the circle, then have Phone A refresh Circle, enter Phone B’s code and approve. Each invite replaces the previous one. Verify reuse fails.
2. Both phones start with sharing off. On each consenting phone tap Start sharing, enable location and notifications, and check for the ongoing notification. Check for fixes outdoors. Verify timestamps, accuracy, speed and battery. Lock both phones and check again after several minutes.
3. Owner saves a place. Walk across its boundary with good GPS reception. The first reliable sample sets the baseline. Look for arrival and departure events. Check the Feed for messages, check-ins and a prearranged simulated SOS. Verify low battery alerts on crossing 15%.
4. Check History for rolling 24-hour windows. Pause from the notification, then verify the other phone clears the latest position. Erase data and check that history and messages disappear. Remove the second member and verify access is revoked.
5. Test denial of permissions, poor network, force stop, relaunch and battery restrictions. Record results on each Android version before relying on any feature.

## Limits and privacy

- Sharing requests GPS/network samples about every four seconds in motion and every 30 seconds at rest and retains at most one history point per minute. Speed comes from the phone. Route lines connect samples directly and may cross gaps. GPS error can produce incorrect alerts. Demo map geography is fictional.
- Alerts poll the last 100 feed entries during active sharing only. The first poll sets a baseline. Delivery can be delayed or missed. SOS is a feed entry only. No emergency calling, crash detection, dispatch, roadside service, insurance, identity protection or hardware tracker network.
- Stopping locally prevents future collection by the service. An offline pause can leave the last position on the server for about a day. Retry Stop and clear latest position when online. History and feed entries expire after 30 days with cleanup every 15 minutes. Leaving deletes your membership, points and feed entries. Places remain until deleted or the circle empties. Uninstalling does not delete server data. There is no password recovery. Members, including new invitees, can view retained history. Screenshots and external copies cannot be recalled.
- HTTPS protects transport. Operators can read data. Device tokens are stored in app-private preferences and hashed on the server. The public OpenStreetMap tile provider can see requested map areas and IP addresses. For larger deployments review https://operations.osmfoundation.org/policies/tiles/ and arrange a suitable provider. Attribution and license at https://www.openstreetmap.org/copyright.
- Tests from the project root use Python and Node 20+.

    python3 -m unittest discover -s server -v
    node test-ui.cjs

The Node test uses a mock document. It does not validate rendering, APK compilation, notifications or real phones.
