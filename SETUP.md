# Connected App setup — your steps in Salesforce

Time: ~10 minutes. Most of it is waiting for OAuth to propagate.

## 1. Get your My Domain URL (30 seconds)

While logged into your Salesforce org, look at your browser address bar. It looks like:
```
https://mcutillo-48163b824854.my.salesforce.com/...
```
Copy everything between `https://` and `/` — that's your `SFDC_DOMAIN`.

## 2. Create the Connected App (3 minutes)

1. Click the **gear icon** (top right) → **Setup**
2. In Quick Find (top left): type `App Manager` → click it
3. Click **New Connected App** (top right) → choose **Create a Connected App** → Continue
4. Fill in:
   - **Connected App Name:** `centralreach-bot-demo`
   - **API Name:** auto-fills
   - **Contact Email:** your email
5. Check **Enable OAuth Settings**
6. **Callback URL:** `http://localhost/callback` (placeholder, not used)
7. **Selected OAuth Scopes** — add these three from the left list:
   - "Manage user data via APIs (api)"
   - "Perform requests at any time (refresh_token, offline_access)"
   - "Full access (full)"
8. Check **Enable Client Credentials Flow** (scroll down a bit)
9. **Save** → confirm the warning popup → **Continue**

## 3. Set the Run-As user (1 minute)

Required for Client Credentials Flow.

1. After saving, you'll see "Manage Consumer Details" — DO NOT click that yet
2. Click **Manage** at the top of the page
3. Click **Edit Policies**
4. Scroll to **Client Credentials Flow** section
5. **Run As:** click the lookup, find yourself, select your user
6. **Save**

## 4. Wait (2-10 minutes)

OAuth changes take 2-10 minutes to propagate. Get a coffee.

## 5. Grab the credentials (1 minute)

1. Go back to **App Manager** → find your `centralreach-bot-demo` app
2. Click the dropdown arrow (▾) on the right → **View**
3. Click **Manage Consumer Details** (top of page)
4. Verify identity if prompted (Salesforce sends a code to your email)
5. Copy **Consumer Key** and **Consumer Secret**

## 6. Drop into .env

Edit `~/Documents/centralreach-bot-demo/.env` and replace the three placeholders:
```
SFDC_DOMAIN=<your My Domain host from step 1>
SFDC_CLIENT_ID=<Consumer Key from step 5>
SFDC_CLIENT_SECRET=<Consumer Secret from step 5>
```

## 7. Test

```bash
cd ~/Documents/centralreach-bot-demo
source .venv/bin/activate
python demo/load_sample_data.py
```

If it works: you'll see "+ Account: Acme ABA Clinic" and 5 more.
If it errors: paste the error and I'll diagnose.
