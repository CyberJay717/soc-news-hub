# Move your local Phase 1.7 profile to GitHub Pages

Browser storage on `http://127.0.0.1:8765` does **not** automatically move to `https://CyberJay717.github.io`. The new site preserves the original storage key names, and includes **PROFILE BACKUP → IMPORT PROFILE .JSON**.

1. Start your **old** Phase 1.7 localhost application with `py -3 server.py`.
2. In the old dashboard, open the browser developer console (F12 → Console).
3. Paste the script below. It downloads a JSON file to **your local device**; it never uploads the data.
4. Open the new GitHub Pages site, select **PROFILE BACKUP**, then **IMPORT PROFILE .JSON**. Choose the downloaded file. Confirm the overwrite and reload.

```javascript
(() => {
  const keys = [
    'soc-news-read-v1', 'soc-news-watch-v1', 'soc-news-saved',
    'soc-news-saved-records-v1', 'soc-news-muted-sources-v1',
    'soc-news-preferred-topics-v1', 'soc-news-muted-keywords-v1',
    'soc-news-fx-off'
  ];
  const storage = Object.fromEntries(keys.filter(k => localStorage.getItem(k) !== null)
    .map(k => [k, localStorage.getItem(k)]));
  const profile = {format:'soc-news-hub-profile', version:1,
    exportedAt:new Date().toISOString(), storage};
  const url = URL.createObjectURL(new Blob([JSON.stringify(profile, null, 2)],
    {type:'application/json'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'soc-news-hub-localhost-profile.json';
  document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
})();
```

**Privacy:** This JSON can contain your personal notes, reading history and preferences. Keep it private. Do not commit it to GitHub or upload it to a public issue. Import overwrites this browser's existing SOC News Hub data.
