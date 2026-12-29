# Gita Daily

Makes and posts one Bhagavad Gita video a day: a Telugu + English one and a Hindi + English one, to YouTube Shorts and Instagram Reels. It runs free on GitHub, with your computer off.

Each 36-second video shows the shloka with its literal English translation, then the literal Telugu or Hindi meaning, then how it applies to life today, over a Krishna painting with a kirtan playing.

## What is where

| File | What it holds |
|---|---|
| `data/verses.csv` | The databank: 368 verses, one a day for a year. Opens in Excel or Google Sheets (save as CSV UTF-8). Add a row to add a day. |
| `config.json` | Page names, titles, hashtags. |
| `assets/backgrounds`, `assets/music` | Pictures and songs. Each needs an entry in `backgrounds.json` or `music.json`, with its credit. |
| `data/state.json` | What was posted. The agent writes this. |

The agent goes through the databank in order, then starts again with the verse shown longest ago. It picks the picture and song at random and avoids recent ones.

## Setup (once)

Connect any one account first if you like. Accounts that are not connected are skipped.

### 1. Put this folder on GitHub
1. Create a free account at github.com and install GitHub Desktop.
2. In GitHub Desktop choose **Add local repository**, pick this folder, let it create the repository, and publish it.
3. Untick **Keep this code private**. Instagram has to download the video from a public address. Your logins are stored as secrets and stay hidden.

### 2. YouTube (two channels)
1. Create a Telugu and a Hindi channel at youtube.com/channel_switcher.
2. At console.cloud.google.com create a project and enable **YouTube Data API v3**.
3. Set up the Google Auth consent screen as **External**, then press **Publish app** so it says **In production**. If it stays in Testing, the login stops working after 7 days.
4. Create an OAuth client of type **Desktop app**. Download its JSON to `.secrets/google_client.json` in this folder.
5. Run `python3 setup/connect_youtube.py te` and pick the Telugu channel. Then run it with `hi` for the Hindi channel. Google warns that the app is unverified. It is your own app, so you can continue.

### 3. Instagram (two accounts)
1. Create both accounts and switch each to a **Professional** account.
2. At developers.facebook.com create an app and add **Instagram**, connect a business portfolio and open **API setup with Unified login**. (Older apps show **API setup with Instagram login**, which also works.)
3. Add each account under **Generate access tokens** and copy its token. If asked, first add it as an Instagram tester and accept the invitation in Instagram. The permissions needed are `instagram_basic` and `instagram_content_publish` (older apps: `instagram_business_basic` and `instagram_business_content_publish`). The usernames in `config.json` must match the accounts.

### 4. Add the logins to GitHub
In the repository open **Settings > Secrets and variables > Actions** and add:

| Secret | From |
|---|---|
| `YT_CLIENT_ID`, `YT_CLIENT_SECRET` | `.secrets/YT_te.txt` |
| `YT_REFRESH_TOKEN_TE`, `YT_REFRESH_TOKEN_HI` | `.secrets/YT_te.txt`, `.secrets/YT_hi.txt` |
| `IG_TOKEN_TE`, `IG_TOKEN_HI` | Step 3 |
| `GH_PAT` | A GitHub fine-grained token for this repository only, with **Secrets: Read and write**. Only for older **Instagram login** keys, which otherwise expire after 60 days. Not needed for Unified login. |

Never paste these into a chat or commit them.

### 5. Start it
On the **Actions** tab open **Daily Gita video > Run workflow**:
1. **check logins** shows which account each login posts to.
2. **dry run** makes the videos without posting. Download them from the run page.
3. **post now** posts today's videos.

To test YouTube quietly, add a repository *variable* `YT_PRIVACY` with the value `private`, and delete it when you are happy.

After that it posts by itself at about 5:47 am India time and retries failures at 8:47 am. GitHub can start a few minutes late. It emails you when a run fails.

## On your own computer
```
pip install imageio-ffmpeg
python3 -m gita make --verse 2.47 --page te
python3 -m unittest tests.test_all
```

## Rights
- AI: the translations and life notes are AI-written. Every caption says so, and Instagram posts carry its AI label.
- Songs from the Instagram or YouTube in-app libraries cannot be added by an automated post, so the music is mixed into the video.
- Sanskrit text: gita/gita on GitHub (Unlicense). The meanings and life notes were written for this project.
- Kirtans: Sri Raman Bihari Das Babaji, listed as CC BY 4.0 on archive.org. That licence requires credit, so every caption includes it. Do not remove it.
- Film and album songs will get copyright claims. Add only music you have the rights to.
- Fonts: Noto, SIL Open Font License (`assets/fonts/OFL.txt`).
