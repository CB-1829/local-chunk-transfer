# local-chunk-transfer

A zero-dependency web app and Python sender script for moving very large files (like merged Minecraft Bedrock `.mcaddon` or `.zip` modpacks) from a Windows laptop to a tablet over local Wi-Fi—by splitting the file into chunks, downloading with retries and progress, and rebuilding it right on the tablet.

## Files

- `sender.py` — Zero-dependency Python 3 server (`http.server` / standard library only)
- `index.html` — Single-file, dark-mode browser receiver UI (zero external dependencies)
- `.nojekyll` — Empty file so GitHub Pages serves cleanly

## 1. Run on Windows Laptop

1. Make sure both your laptop and tablet are on the **same Wi-Fi network**.
2. Open PowerShell or Command Prompt in this folder and run:
   ```powershell
   python sender.py
   ```
   Or pass the file path and optional port directly:
   ```powershell
   python sender.py "C:\path\to\your-modpack.mcaddon" 8080
   ```
3. You can also pass `--no-hash` if you want instant startup for multi-GB files without computing SHA-256 up front.
4. Note the URL printed in the terminal (for example, `http://192.168.1.42:8080`). If Windows Firewall prompts you, allow access on **Private networks**.

## 2. Receive on Tablet

### Recommended (fastest, no HTTPS warnings):
Open the exact URL printed by `sender.py` directly in your tablet's browser:
```text
http://<laptop-ip>:8080
```
`sender.py` serves `index.html` directly and pre-fills the server address automatically.

### Or via GitHub Pages:
Open `https://cb-1829.github.io/local-chunk-transfer/` and enter `http://<laptop-ip>:8080` in the server URL box.

> **Note:** Modern mobile browsers often block `https://` pages (like GitHub Pages) from fetching `http://` local Wi-Fi addresses (mixed content / Private Network Access). If you see a blocked request message, just open `http://<laptop-ip>:8080` directly on the tablet.

## 3. Enable GitHub Pages (optional)

1. Go to **Settings → Pages** in this repository.
2. Under **Build and deployment**, select **Deploy from a branch**.
3. Choose branch `main` and folder `/ (root)`, then click **Save**.
4. Your hosted page will be available at `https://cb-1829.github.io/local-chunk-transfer/`.

## Huge File Tip

When supported (such as Chromium-based browsers), you can use **Stream to Disk** (File System Access API) to write chunks straight to storage without holding the entire file in RAM. On Safari/iOS/older tablet browsers, chunks are reassembled in memory as a `Blob` and downloaded—closing other tabs helps keep memory free.
