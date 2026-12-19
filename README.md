# मोह माया समाचार (themohmayasamachar.in)

Jekyll news site, GitHub Pages par free host hota hai. No build step needed on your side: GitHub khud build karta hai.

## Naya article kaise daalein
1. `_posts/` folder mein nayi file banao: `YYYY-MM-DD-short-name.md` (example: `2026-12-20-india-vs-aus.md`).
2. Upar ye front matter likho, phir neeche article:

```
---
title: "Headline yahan"
summary: "Ek line ka summary"
categories: khel        # desh | duniya | tech | jobs | khel | manoranjan | vyang
lang: hi                # hi ya en
image: /assets/img/photo.jpg   # optional
---
Article text yahan (Markdown).
```
3. Commit + push. 1-2 minute mein site par live.

GitHub website par bhi kar sakte ho: repo > `_posts` > Add file > Create new file.

## Ek baar ka setup
1. GitHub par **public** repo banao, e.g. `themohmayasamachar`, aur ye saari files upload/push karo.
2. Repo > Settings > Pages > Source: `Deploy from a branch`, branch `main`, folder `/ (root)`.
3. Custom domain: `themohmayasamachar.in` (CNAME file already hai). DNS check hone ke baad "Enforce HTTPS" tick karo.

## GoDaddy DNS (themohmayasamachar.in > DNS > Manage)
Purane `A @` record (GoDaddy website wala, "WebsiteBuilder Site") ko hatao/edit karo, phir:

| Type  | Name | Value                    |
|-------|------|--------------------------|
| A     | @    | 185.199.108.153          |
| A     | @    | 185.199.109.153          |
| A     | @    | 185.199.110.153          |
| A     | @    | 185.199.111.153          |
| CNAME | www  | ankitryadav7.github.io   |

Same setup jo ankitryadav7.in portfolio mein hai.

## Auto-news bot (GitHub Actions + Gemini, free)
`.github/workflows/auto-news.yml` din mein 3 baar chalta hai (7 AM, 1 PM, 7 PM IST). Har category (desh, duniya, tech, jobs, khel, manoranjan) se 1 nayi khabar:
1. `scripts/feeds.json` ke RSS feeds (The Hindu, BBC, Google News) se latest khabar uthata hai.
2. Gemini se 90-170 words ka **apne shabdon mein summary** likhwata hai, sirf source ke facts se.
3. `_posts/` mein file banake commit karta hai. Har post ke neeche source link hota hai.
4. `_data/seen_sources.json` se duplicate rokta hai.

Full article kabhi copy nahi hota (copyright safe). Vyang (satire) auto nahi hai, woh khud likho.

### Ek baar ka setup
1. https://aistudio.google.com/apikey se free Gemini API key banao.
2. Repo > Settings > Secrets and variables > Actions > **New repository secret**: name `GEMINI_API_KEY`, value = key.
3. Optional (Variables tab): `NEWS_LANG` = `hinglish` / `hi` / `en`, `MAX_PER_CATEGORY` = `1`, `GEMINI_MODEL` = `gemini-flash-latest`.
4. Actions tab > "Auto news" > **Run workflow** se pehla test chalao.

Feeds badalne hain toh `scripts/feeds.json` edit karo. Bot band karna ho toh Actions > Auto news > Disable workflow.

## Local preview (optional)
```
gem install jekyll jekyll-feed jekyll-seo-tag jekyll-sitemap
jekyll serve
```
