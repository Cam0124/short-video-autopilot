# Setup: free version, Instagram + YouTube Shorts

About 30-45 minutes, once. Every key goes in GitHub: repo **Settings > Secrets and variables > Actions > New repository secret**.

## 1. Gemini key (writes the story, draws the images)

1. Go to https://aistudio.google.com signed in with the Google account that has Google AI Pro.
2. Click the credits alert on the left and choose **Redeem and Continue**. Set up billing when asked (Google needs a one-time $5 prepayment before the monthly $10 credits apply).
3. Click **Get API key > Create API key**.
4. Save it as secret `GEMINI_API_KEY`.

## 2. YouTube channel

1. Create the channel (youtube.com > your avatar > Create a channel). Use the series name.
2. In https://console.cloud.google.com pick the same project as your Gemini key, open **APIs & Services > Library**, enable **YouTube Data API v3**.
3. **OAuth consent screen**: External, app name anything, your email. Add yourself as a test user, then click **Publish app** so access doesn't expire after 7 days (Google shows an "unverified app" warning for your own app; that's fine).
4. **Credentials > Create credentials > OAuth client ID > Web application**. Under Authorized redirect URIs add `https://developers.google.com/oauthplayground`. Copy the client ID and secret.
5. Open https://developers.google.com/oauthplayground, click the gear icon, tick **Use your own OAuth credentials**, paste the ID and secret.
6. In the scope box type `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl`, click **Authorize APIs**, sign in with the channel's account, then **Exchange authorization code for tokens**.
7. Save three secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` (the refresh token from the playground).

## 3. Instagram (optional, skip for now)

The series posts to YouTube only until this is done. To add Instagram later, finish these steps and put `instagram` back in `platforms` in `niches/tiny-island.yaml`.

Instagram only allows posting through its API for Professional accounts linked to a Facebook Page.

1. Create the Instagram account, then **Settings > Account type and tools > Switch to professional account** (Creator is fine).
2. Create a Facebook Page with the series name and link the Instagram account to it (Page settings > Linked accounts).
3. Go to https://developers.facebook.com/apps, **Create app**, type **Business**.
4. Open https://developers.facebook.com/tools/explorer, pick your app, and under **User or Page** choose **Get User Access Token** with these permissions: `instagram_basic`, `instagram_content_publish`, `instagram_manage_comments`, `pages_show_list`, `pages_read_engagement`, `business_management`.
5. Click the blue **i** next to the token > **Open in Access Token Tool** > **Extend Access Token**. Copy the long-lived token back into the Explorer.
6. In the Explorer run `me/accounts`. Copy your Page's `access_token` (this one does not expire) and its `id`.
7. Run `<page id>?fields=instagram_business_account`. Copy the `id` inside.
8. Save secrets: `META_PAGE_TOKEN` (the page token) and `IG_USER_ID` (the instagram_business_account id).

## 4. Turn it on

1. In the repo open **Actions**, enable workflows if GitHub asks.
2. Open **Produce videos > Run workflow** to make the first episode now.
3. It shows up under **Issues** with the script and a link to the video. Comment `/approve` to post it, or `/skip`.

After the review period (`review_until` in `niches/tiny-island.yaml`) episodes post on their own at 12 PM and 5 PM Eastern (10 AM and 3 PM Denver).

## Changing the series

Edit `niches/tiny-island.yaml`: the name, the story bible, the art style, and the free voice (`kokoro_voice`: try `am_puck`, `am_michael`, `am_fenrir`, `af_heart`, `af_bella`, `af_nova`).
