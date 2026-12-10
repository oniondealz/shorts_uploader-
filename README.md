# Shorts Uploader
Drop a folder into `queue/` with `video.mp4`, `cover.jpg` (optional), `captions.srt` (optional) and `post.json`.
GitHub Actions uploads it to every platform that has its secrets set, and writes `status.json` with the result.

- Each platform is skipped until its secrets are added. When you connect a new platform, every queued
  video that hasn't gone there yet is uploaded to it (run **Actions → Upload shorts → Run workflow**).
- Failed uploads are retried once a day, and the daily run also keeps the Instagram and TikTok logins fresh.

Secrets go in **Settings → Secrets and variables → Actions → New repository secret**.

## 0. GH_PAT (needed for Instagram and TikTok)
TikTok replaces its login now and then, and Instagram's expires after 60 days. This token lets the uploader save the new ones by itself.
1. github.com → your photo → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token.
2. Repository access: **Only select repositories** → `shorts_uploader-`. Expiration: the longest allowed.
3. Repository permissions: **Secrets: Read and write** and **Actions: Read and write**.
4. Save it as the secret `GH_PAT`.

## 1. Instagram (account must be Creator or Business)
1. developers.facebook.com → My Apps → Create app → use case **Other** → type **Business**.
2. Add the **Instagram** product → **API setup with Unified login** (new apps no longer get "Instagram login"; both work).
3. Add account → invite your Instagram as a tester → accept it on instagram.com (Settings → Website permissions → Apps and websites → Tester invites) → **Generate token** (shown only once, copy it right away).
4. Save the token as `IG_ACCESS_TOKEN`, and the number shown next to your account as `IG_USER_ID`.
5. Run **Actions → Upload shorts → Run workflow**.

## 2. TikTok
1. Turn on GitHub Pages: repo **Settings → Pages → Deploy from a branch → main / (root)**.
   The sign-in page will be `https://oniondealz.github.io/shorts_uploader-/tiktok.html`.
2. developers.tiktok.com → Manage apps → **Connect an app**. Fill in:
   - Terms of service URL and website: `https://oniondealz.github.io/shorts_uploader-/`
   - Privacy policy: `https://oniondealz.github.io/shorts_uploader-/privacy.html`
   - Products: **Login Kit** and **Content Posting API** (turn on **Direct Post**).
   - Scopes: `user.info.basic`, `video.upload`, `video.publish`.
   - Login Kit redirect URI: `https://oniondealz.github.io/shorts_uploader-/tiktok.html`
3. Save the app's **Client key** as `TIKTOK_CLIENT_KEY` and **Client secret** as `TIKTOK_CLIENT_SECRET`.
   (Until the app is approved, add your TikTok account under **Sandbox → Target users** and use the sandbox key and secret.)
4. Open the `tiktok.html` page, paste the Client key, sign in, and copy the code it shows.
5. Within a few minutes: **Actions → Connect TikTok → Run workflow**, paste the code. It saves the login and starts the upload.

### How TikTok posts
Until TikTok approves the app (submit it for review in the developer portal), TikTok won't let it post publicly.
In the meantime each video is sent to your **TikTok inbox**: open TikTok, tap the notification, and post it.
After approval, videos post publicly by themselves. To force one way, add an Actions **variable**
`TIKTOK_MODE` = `direct` or `inbox` (default `auto`).
