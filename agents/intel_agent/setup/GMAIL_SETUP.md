# Gmail Setup for ESO Agent

Gmail uses OAuth 2.0 — similar to how you set up Microsoft, but through Google Cloud Console.
You only need to do this once. The token refreshes automatically after that.

---

## Step 1 — Create a Google Cloud Project

1. Go to https://console.cloud.google.com
2. Click the project dropdown (top left) → **New Project**
3. Name it `ESO Agent` → **Create**
4. Make sure the new project is selected in the dropdown

---

## Step 2 — Enable the Gmail API

1. In the left sidebar → **APIs & Services** → **Library**
2. Search for **Gmail API**
3. Click it → **Enable**

---

## Step 3 — Create OAuth 2.0 Credentials

1. Left sidebar → **APIs & Services** → **Credentials**
2. Click **+ Create Credentials** → **OAuth client ID**
3. If prompted to configure consent screen:
   - Choose **External**
   - App name: `ESO Agent`
   - Your email for support + developer contact
   - Save and continue through the rest (defaults are fine)
   - On the **Scopes** step — skip, we add scopes in code
   - On the **Test users** step — add your Gmail address
   - Back to dashboard
4. Now create the credential:
   - Application type: **Desktop app**
   - Name: `ESO Agent`
   - Click **Create**
5. Click **Download JSON** on the popup
6. Save the file as `gmail_credentials.json` in your Creds folder:
   `C:\Users\Studio\Desktop\Creds\gmail_credentials.json`

---

## Step 4 — Run the Gmail auth script

```
python agents/intel_agent/setup/auth_gmail.py
```

- A browser window will open asking you to sign in to Google
- Sign in with the Gmail account you want the agent to read
- Click **Allow**
- Done — a `gmail_token.json` is saved to your Creds folder

---

## That's it

The agent will now read your Gmail inbox alongside Outlook.
Add Gmail labels to `WATCHED_LABELS` in `gmail.py` the same way you add Outlook folders.
