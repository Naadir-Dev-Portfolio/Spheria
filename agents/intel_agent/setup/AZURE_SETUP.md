# Azure App Registration — One-Time Setup
## Do this once. Takes about 5 minutes.

This gives the ESO agent permission to read and write your Microsoft To-Do list.
It's free. You're not paying for anything.

---

## Step 1 — Create the App

1. Go to **https://portal.azure.com**
2. Sign in with your **personal Microsoft account** (the one your To-Do is on)
3. In the search bar at the top, type **"App registrations"** and click it
4. Click **"+ New registration"**
5. Fill in:
   - **Name:** `ESO Agent`
   - **Supported account types:** Select **"Accounts in any organizational directory and personal Microsoft accounts"**
   - **Redirect URI:** Select `Public client/native (mobile & desktop)` from the dropdown, then enter: `http://localhost:8000`
6. Click **Register**

---

## Step 2 — Copy Your Client ID

After registering, you'll land on the app overview page.

- Copy the **Application (client) ID** — it looks like: `a1b2c3d4-1234-5678-abcd-ef1234567890`
- You'll also see **Directory (tenant) ID** — copy this too

Open `agents/intel_agent/setup/credentials.json` and paste them in.

---

## Step 3 — Add Permissions

1. In the left sidebar, click **"API permissions"**
2. Click **"+ Add a permission"**
3. Click **"Microsoft Graph"**
4. Click **"Delegated permissions"**
5. Search for and tick each of these:
   - `Tasks.ReadWrite`
   - `Mail.Read`
   - `Calendars.Read`
6. Click **"Add permissions"**

You do NOT need to click "Grant admin consent" — that's for work accounts. Skip it.

---

## Step 4 — Run the Auth Script

Open a terminal in your project folder and run:

```
python agents/intel_agent/setup/auth.py
```

It will print a URL and a short code. Open the URL in your browser, enter the code, and sign in with your Microsoft account. Takes 30 seconds.

When it's done it will save a token file locally. You only ever need to do this once — the agent refreshes its own token from then on.

---

## Step 5 — Test the Connection

```
python agents/intel_agent/setup/test_connection.py
```

This will print your current To-Do lists. If you see them — everything is working.

---

## What You End Up With

```
agents/intel_agent/setup/
  credentials.json     ← Your Client ID and Tenant ID (you fill this in)
  token_cache.bin      ← Auto-generated after auth. Never share this file.
```

The `token_cache.bin` file is your authentication token. Treat it like a password — don't commit it to GitHub. The `.gitignore` file already excludes it.
