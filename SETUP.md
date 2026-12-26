# Setup: free version, YouTube Shorts + Instagram + Facebook

About 30-45 minutes, once. Every key goes in GitHub: repo **Settings > Secrets and variables > Actions > New repository secret**.

Each workflow lists the keys it uses by name, so a new kind of key also needs a line under `env:` there. Don't hand over all secrets at once: GitHub holds such runs for approval in public repositories.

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

## 3. Instagram and Facebook

Posted through [Zernio](https://zernio.com), which is free for two connected accounts and needs no Meta developer account.

1. Create the Instagram account, then **Settings > Account type and tools > Switch to professional account** (Creator is fine).
2. Create a Facebook Page with the series name. Personal profiles can't be posted to.
3. Sign up at https://zernio.com, connect the Instagram account and the Page, and create an API key.
4. Save it as secret `ZERNIO_API_KEY`.
5. Run **Actions > Instagram and Facebook** with the niche. It lists the connected accounts and posts nothing.
6. In `niches/tiny-island.yaml`, put those names under `zernio_accounts` and add `instagram` and `facebook` to `platforms`.
   To send an episode that is already on YouTube, run the same workflow with its release tag (`episode-...`).

## 4. Turn it on

1. In the repo open **Actions**, enable workflows if GitHub asks.
2. Open **Produce videos > Run workflow** to make the first episode now.
3. It shows up under **Issues** with the script and a link to the video. Comment `/approve` to post it, or `/skip`.

After the review period (`review_until` in `niches/tiny-island.yaml`) episodes post on their own at 12 PM and 5 PM Eastern (10 AM and 3 PM Denver).

## Changing the series

Edit `niches/tiny-island.yaml`: the name, the story bible, the art style, and the free voice (`kokoro_voice`: try `am_puck`, `am_michael`, `am_fenrir`, `af_heart`, `af_bella`, `af_nova`).
