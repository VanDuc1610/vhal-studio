(() => {
  "use strict";

  const MAX_FILES = 300;
  const MAX_TOTAL_BYTES = 4 * 1024 * 1024; // 4 MB
  const MAX_SINGLE_BYTES = 1 * 1024 * 1024; // 1 MB
  const MAX_SCENE_BYTES = 256 * 1024; // 256 KB (§16.4)

  const IGNORED_DIRS = new Set([
    ".git",
    ".pio",
    ".vscode",
    ".settings",
    "build",
    "Debug",
    "Release",
    "Drivers",
    "Middlewares",
    "managed_components",
  ]);

  const ALLOWED_EXTS = new Set([
    ".c",
    ".h",
    ".cpp",
    ".hpp",
    ".hh",
    ".ino",
    ".ioc",
    ".ini",
    ".json",
    ".txt",
    ".md",
    ".csv",
  ]);

  function isIgnoredDirName(name) {
    return IGNORED_DIRS.has(name) || name.startsWith("cmake-build-");
  }

  function normalizeRelPath(rawPath) {
    return String(rawPath || "")
      .replace(/\\/g, "/")
      .replace(/^\/+/, "")
      .replace(/\/+/g, "/");
  }

  function validatePath(path) {
    if (!path || path.startsWith("/") || /^[A-Za-z]:/.test(path)) return false;
    if (/[\x00-\x1f]/.test(path)) return false;
    const parts = path.split("/");
    return parts.every((seg) => seg && seg !== "." && seg !== "..");
  }

  /**
   * Apply PROJECT_SPEC §13.2 ignore list in the browser BEFORE reading file content.
   * @param {string} rawPath
   * @param {number} [sizeBytes]
   * @returns {{ keep: boolean, reason?: string }}
   */
  function checkFileFilter(rawPath, sizeBytes = 0) {
    const clean = normalizeRelPath(rawPath);
    if (!clean) return { keep: false, reason: "đường dẫn rỗng" };

    const parts = clean.split("/");
    for (let i = 0; i < parts.length - 1; i++) {
      if (isIgnoredDirName(parts[i])) {
        return {
          keep: false,
          reason: `thư mục ${parts[i]}/ nằm trong danh sách bỏ qua (13.2)`,
        };
      }
    }

    const base = parts[parts.length - 1];
    if (!base || base.startsWith("._")) {
      return { keep: false, reason: "file ẩn hệ thống" };
    }

    const dotIdx = base.lastIndexOf(".");
    const ext = dotIdx >= 0 ? base.slice(dotIdx).toLowerCase() : "";
    if (!ALLOWED_EXTS.has(ext)) {
      return { keep: false, reason: `đuôi file '${ext || "(không có)"}' không thuộc danh sách cho phép` };
    }

    if (ext === ".json") {
      const lower = base.toLowerCase();
      if (lower !== "vhal.json" && lower !== "scene.json" && lower !== "system.json" && lower !== "pinout.json") {
        return { keep: false, reason: "file .json khác vhal.json, scene.json, system.json và pinout.json bị bỏ qua" };
      }
      if ((lower === "scene.json" || lower === "system.json") && typeof sizeBytes === "number" && sizeBytes > MAX_SCENE_BYTES) {
        return { keep: false, reason: `${lower} vượt quá giới hạn 256 KB` };
      }
    }

    if (typeof sizeBytes === "number" && sizeBytes > MAX_SINGLE_BYTES) {
      return { keep: false, reason: "kích thước vượt quá giới hạn 1 MB/file" };
    }

    return { keep: true };
  }

  /**
   * Strip common top-level directory prefix (e.g. "MyProj/Core/Src/main.c" -> "Core/Src/main.c").
   */
  function stripCommonRoot(files) {
    if (!Array.isArray(files) || files.length === 0) return files;
    const splitPaths = files.map((f) => normalizeRelPath(f.path).split("/"));
    if (splitPaths.some((p) => p.length < 2)) {
      return files.map((f) => ({ path: normalizeRelPath(f.path), content: f.content }));
    }
    const firstRoot = splitPaths[0][0];
    if (!splitPaths.every((p) => p[0] === firstRoot)) {
      return files.map((f) => ({ path: normalizeRelPath(f.path), content: f.content }));
    }
    return files.map((f, idx) => ({
      path: splitPaths[idx].slice(1).join("/"),
      content: f.content,
    }));
  }

  function enforceLimits(files, ignored) {
    const kept = [];
    const warnings = [];
    let totalBytes = 0;

    for (const f of files) {
      if (!validatePath(f.path)) {
        ignored.push({ path: f.path, reason: "đường dẫn không hợp lệ" });
        continue;
      }
      const byteLen = new TextEncoder().encode(f.content || "").length;
      if (f.path.toLowerCase() === "scene.json" && byteLen > MAX_SCENE_BYTES) {
        ignored.push({ path: f.path, reason: "scene.json vượt quá 256 KB" });
        continue;
      }
      if (byteLen > MAX_SINGLE_BYTES) {
        ignored.push({ path: f.path, reason: "vượt quá 1 MB/file" });
        continue;
      }
      if (kept.length >= MAX_FILES) {
        warnings.push(`Vượt giới hạn ${MAX_FILES} file — các file thừa đã bị bỏ qua.`);
        ignored.push({ path: f.path, reason: `vượt giới hạn ${MAX_FILES} file` });
        continue;
      }
      if (totalBytes + byteLen > MAX_TOTAL_BYTES) {
        warnings.push("Vượt giới hạn tổng dung lượng 4 MB — một số file đã bị bỏ qua.");
        ignored.push({ path: f.path, reason: "vượt giới hạn tổng 4 MB" });
        continue;
      }
      totalBytes += byteLen;
      kept.push(f);
    }

    return { files: kept, ignored, warnings };
  }

  /**
   * Read project files from <input type="file" webkitdirectory> FileList.
   */
  async function readFromFileList(fileList) {
    const rawFiles = [];
    const ignored = [];
    let totalBytes = 0;

    for (const file of Array.from(fileList || [])) {
      const rel = normalizeRelPath(file.webkitRelativePath || file.name);
      const decision = checkFileFilter(rel, file.size);
      if (!decision.keep) {
        ignored.push({ path: rel, reason: decision.reason });
        continue;
      }
      if (rawFiles.length >= MAX_FILES || totalBytes + file.size > MAX_TOTAL_BYTES) {
        ignored.push({ path: rel, reason: "vượt giới hạn 300 file / 4 MB" });
        continue;
      }
      const content = await file.text();
      totalBytes += file.size;
      rawFiles.push({ path: rel, content });
    }

    const stripped = stripCommonRoot(rawFiles);
    return enforceLimits(stripped, ignored);
  }

  function readAllDirectoryEntries(dirReader) {
    return new Promise((resolve, reject) => {
      const all = [];
      function step() {
        dirReader.readEntries(
          (batch) => {
            if (!batch || batch.length === 0) {
              resolve(all);
            } else {
              all.push(...batch);
              step();
            }
          },
          (err) => reject(err)
        );
      }
      step();
    });
  }

  function fileFromEntry(fileEntry) {
    return new Promise((resolve, reject) => {
      fileEntry.file(resolve, reject);
    });
  }

  /**
   * Read dropped folder(s) or .zip from Drag & Drop DataTransfer.
   * Crucially skips ignored directories (Drivers/, .git/, etc.) BEFORE calling createReader().
   */
  async function readFromDataTransfer(dataTransfer) {
    const items = Array.from(dataTransfer.items || []);

    // Single .zip file dropped
    if (items.length === 1 && items[0].kind === "file") {
      const maybeFile = items[0].getAsFile();
      if (maybeFile && maybeFile.name.toLowerCase().endsWith(".zip")) {
        return readFromZipFile(maybeFile);
      }
    }

    const entries = items
      .map((it) => (typeof it.webkitGetAsEntry === "function" ? it.webkitGetAsEntry() : null))
      .filter(Boolean);

    if (entries.length === 0) {
      return readFromFileList(dataTransfer.files);
    }

    const rawFiles = [];
    const ignored = [];
    let totalBytes = 0;

    async function walk(entry, prefix) {
      const rel = prefix ? `${prefix}/${entry.name}` : entry.name;

      if (entry.isDirectory) {
        if (prefix && isIgnoredDirName(entry.name)) {
          ignored.push({
            path: `${rel}/`,
            reason: `thư mục ${entry.name}/ không đọc (bỏ qua ở trình duyệt theo 13.2)`,
          });
          return; // Never traverse Drivers/ or .git/
        }
        const reader = entry.createReader();
        const children = await readAllDirectoryEntries(reader);
        for (const child of children) {
          await walk(child, rel);
        }
        return;
      }

      if (entry.isFile) {
        const decision = checkFileFilter(rel, 0);
        if (!decision.keep) {
          ignored.push({ path: rel, reason: decision.reason });
          return;
        }
        if (rawFiles.length >= MAX_FILES) {
          ignored.push({ path: rel, reason: `vượt giới hạn ${MAX_FILES} file` });
          return;
        }
        const file = await fileFromEntry(entry);
        if (file.size > MAX_SINGLE_BYTES || totalBytes + file.size > MAX_TOTAL_BYTES) {
          ignored.push({ path: rel, reason: "vượt giới hạn dung lượng (1 MB/file, 4 MB tổng)" });
          return;
        }
        const content = await file.text();
        totalBytes += file.size;
        rawFiles.push({ path: rel, content });
      }
    }

    for (const entry of entries) {
      await walk(entry, "");
    }

    const stripped = stripCommonRoot(rawFiles);
    return enforceLimits(stripped, ignored);
  }

  /**
   * Read project files from a .zip File/Blob.
   */
  async function readFromZipFile(file) {
    if (!window.VhalZip) {
      throw new Error("Thiếu module VhalZip.");
    }
    const buf = await file.arrayBuffer();
    const { files, ignored } = await window.VhalZip.unzip(buf, (path, size) =>
      checkFileFilter(path, size)
    );
    const stripped = stripCommonRoot(files);
    return enforceLimits(stripped, ignored);
  }

  /**
   * Pick the primary entry file to open & mark as main in a multi-file project.
   */
  function pickMainFile(files) {
    if (!Array.isArray(files) || files.length === 0) return null;
    const paths = files.map((f) => f.path);

    // 1. Classic entry points
    const preferred = [
      /^Core\/Src\/main\.c$/i,
      /^src\/main\.(c|cpp)$/i,
      /^main\/main\.(c|cpp)$/i,
      /^main\.(c|cpp)$/i,
    ];
    for (const re of preferred) {
      const hit = paths.find((p) => re.test(p));
      if (hit) return hit;
    }

    // 2. Sketch .ino containing setup()
    const inos = files.filter((f) => f.path.toLowerCase().endsWith(".ino"));
    if (inos.length > 0) {
      const withSetup = inos.find((f) => /\bvoid\s+setup\s*\(/.test(f.content || ""));
      return (withSetup || inos[0]).path;
    }

    // 3. Any .c / .cpp with main() or app_main()
    const src = files.filter((f) => /\.(c|cpp)$/i.test(f.path));
    const withMain = src.find((f) => /\b(int\s+main|void\s+app_main)\s*\(/.test(f.content || ""));
    if (withMain) return withMain.path;
    if (src.length > 0) return src[0].path;

    return paths[0];
  }

  /* ---------- IndexedDB Persistence (wrapped in try/catch) ---------- */
  const IDB_NAME = "vhal_sandbox_v1";
  const IDB_STORE = "state";
  const IDB_KEY = "current_project";

  function openDb() {
    return new Promise((resolve, reject) => {
      if (typeof window.indexedDB === "undefined") {
        reject(new Error("IndexedDB unavailable"));
        return;
      }
      const req = window.indexedDB.open(IDB_NAME, 1);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(IDB_STORE)) {
          db.createObjectStore(IDB_STORE);
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error || new Error("IndexedDB open error"));
    });
  }

  const HAS_RECENT_LS_KEY = "vhal_has_recent_project";

  async function saveProjectState(state) {
    try {
      if (state && Array.isArray(state.files) && state.files.length > 0) {
        window.localStorage?.setItem?.(HAS_RECENT_LS_KEY, "1");
      }
      const db = await openDb();
      await new Promise((resolve, reject) => {
        const tx = db.transaction(IDB_STORE, "readwrite");
        tx.objectStore(IDB_STORE).put(state, IDB_KEY);
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
      });
      db.close();
    } catch (_err) {
      // Silently ignore IndexedDB failures per spec
    }
  }

  async function loadProjectState() {
    try {
      const db = await openDb();
      const val = await new Promise((resolve, reject) => {
        const tx = db.transaction(IDB_STORE, "readonly");
        const req = tx.objectStore(IDB_STORE).get(IDB_KEY);
        req.onsuccess = () => resolve(req.result || null);
        req.onerror = () => reject(req.error);
      });
      db.close();
      return val;
    } catch (_err) {
      return null;
    }
  }

  async function clearProjectState() {
    try {
      window.localStorage?.removeItem?.(HAS_RECENT_LS_KEY);
      const db = await openDb();
      await new Promise((resolve, reject) => {
        const tx = db.transaction(IDB_STORE, "readwrite");
        tx.objectStore(IDB_STORE).delete(IDB_KEY);
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
      });
      db.close();
    } catch (_err) {
      // Ignore
    }
  }

  window.VhalProject = {
    MAX_FILES,
    MAX_TOTAL_BYTES,
    MAX_SINGLE_BYTES,
    checkFileFilter,
    validatePath,
    normalizeRelPath,
    stripCommonRoot,
    readFromFileList,
    readFromDataTransfer,
    readFromZipFile,
    pickMainFile,
    saveProjectState,
    loadProjectState,
    clearProjectState,
  };
})();
