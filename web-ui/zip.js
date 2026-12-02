(() => {
  "use strict";

  const encoder = new TextEncoder();
  const decoder = new TextDecoder("utf-8", { fatal: false });

  // Standard IEEE 802.3 CRC32 lookup table
  const CRC_TABLE = new Uint32Array(256);
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let k = 0; k < 8; k++) {
      c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
    CRC_TABLE[i] = c >>> 0;
  }

  function crc32(bytes) {
    let crc = 0xffffffff;
    for (let i = 0; i < bytes.length; i++) {
      crc = CRC_TABLE[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8);
    }
    return (crc ^ 0xffffffff) >>> 0;
  }

  async function inflateRaw(compressedBytes) {
    if (typeof DecompressionStream !== "function") {
      throw new Error("Trình duyệt không hỗ trợ DecompressionStream('deflate-raw') để giải nén .zip.");
    }
    const ds = new DecompressionStream("deflate-raw");
    const writer = ds.writable.getWriter();
    writer.write(compressedBytes);
    writer.close();
    const res = new Response(ds.readable);
    const buf = await res.arrayBuffer();
    return new Uint8Array(buf);
  }

  /**
   * Find End of Central Directory (EOCD) signature 0x06054b50 from the end of buffer.
   */
  function findEocd(view) {
    const minOffset = Math.max(0, view.byteLength - 65557);
    for (let i = view.byteLength - 22; i >= minOffset; i--) {
      if (view.getUint32(i, true) === 0x06054b50) {
        return i;
      }
    }
    return -1;
  }

  /**
   * Unzip an ArrayBuffer containing a standard ZIP archive (Store method 0 or Deflate method 8).
   * Applies shouldKeep(path, uncompressedSize) BEFORE decompressing so ignored folders (e.g. Drivers/)
   * are skipped immediately without reading/decompressing.
   *
   * @param {ArrayBuffer} arrayBuffer
   * @param {(path: string, size: number) => { keep: boolean, reason?: string }} [shouldKeep]
   * @returns {Promise<{ files: Array<{path: string, content: string}>, ignored: Array<{path: string, reason: string}> }>}
   */
  async function unzip(arrayBuffer, shouldKeep) {
    const bytes = new Uint8Array(arrayBuffer);
    const view = new DataView(arrayBuffer);
    const eocdOffset = findEocd(view);
    if (eocdOffset < 0) {
      throw new Error("File .zip không hợp lệ (không tìm thấy End of Central Directory).");
    }

    const totalEntries = view.getUint16(eocdOffset + 10, true);
    const cdOffset = view.getUint32(eocdOffset + 16, true);

    const files = [];
    const ignored = [];
    let pos = cdOffset;

    for (let idx = 0; idx < totalEntries; idx++) {
      if (pos + 46 > view.byteLength || view.getUint32(pos, true) !== 0x02014b50) {
        break;
      }

      const method = view.getUint16(pos + 10, true);
      const compSize = view.getUint32(pos + 20, true);
      const uncompSize = view.getUint32(pos + 24, true);
      const nameLen = view.getUint16(pos + 28, true);
      const extraLen = view.getUint16(pos + 30, true);
      const commentLen = view.getUint16(pos + 32, true);
      const localHeaderOffset = view.getUint32(pos + 42, true);

      const nameBytes = bytes.subarray(pos + 46, pos + 46 + nameLen);
      const rawPath = decoder.decode(nameBytes).replace(/\\/g, "/");
      pos += 46 + nameLen + extraLen + commentLen;

      // Skip directory entries
      if (!rawPath || rawPath.endsWith("/")) continue;

      if (shouldKeep) {
        const decision = shouldKeep(rawPath, uncompSize);
        if (!decision.keep) {
          ignored.push({ path: rawPath, reason: decision.reason || "bị bỏ qua" });
          continue;
        }
      }

      if (localHeaderOffset + 30 > view.byteLength || view.getUint32(localHeaderOffset, true) !== 0x04034b50) {
        ignored.push({ path: rawPath, reason: "header ZIP lỗi" });
        continue;
      }

      const localNameLen = view.getUint16(localHeaderOffset + 26, true);
      const localExtraLen = view.getUint16(localHeaderOffset + 28, true);
      const dataStart = localHeaderOffset + 30 + localNameLen + localExtraLen;
      const dataEnd = dataStart + compSize;

      if (dataEnd > view.byteLength) {
        ignored.push({ path: rawPath, reason: "dữ liệu ZIP bị cắt" });
        continue;
      }

      const compSlice = bytes.subarray(dataStart, dataEnd);
      let rawBytes;
      if (method === 0) {
        rawBytes = compSlice;
      } else if (method === 8) {
        rawBytes = await inflateRaw(compSlice);
      } else {
        ignored.push({ path: rawPath, reason: `phương thức nén ZIP (${method}) không hỗ trợ` });
        continue;
      }

      files.push({ path: rawPath, content: decoder.decode(rawBytes) });
    }

    return { files, ignored };
  }

  /**
   * Create a standard uncompressed (Store, method 0) ZIP archive from [{path, content}].
   * @param {Array<{path: string, content: string}>} files
   * @returns {Blob}
   */
  function zipStore(files) {
    const localParts = [];
    const centralParts = [];
    let offset = 0;

    for (const file of files) {
      const nameBytes = encoder.encode(String(file.path).replace(/\\/g, "/"));
      const dataBytes = encoder.encode(String(file.content ?? ""));
      const crc = crc32(dataBytes);
      const size = dataBytes.length;

      // Local File Header (30 bytes + name)
      const localHeader = new Uint8Array(30 + nameBytes.length);
      const lv = new DataView(localHeader.buffer);
      lv.setUint32(0, 0x04034b50, true);
      lv.setUint16(4, 20, true);         // version needed
      lv.setUint16(6, 0x0800, true);     // UTF-8 filename flag
      lv.setUint16(8, 0, true);          // method 0 (store)
      lv.setUint16(10, 0, true);         // mod time
      lv.setUint16(12, 0x5421, true);    // mod date
      lv.setUint32(14, crc, true);
      lv.setUint32(18, size, true);
      lv.setUint32(22, size, true);
      lv.setUint16(26, nameBytes.length, true);
      lv.setUint16(28, 0, true);         // extra len
      localHeader.set(nameBytes, 30);

      localParts.push(localHeader, dataBytes);

      // Central Directory Header (46 bytes + name)
      const cdHeader = new Uint8Array(46 + nameBytes.length);
      const cv = new DataView(cdHeader.buffer);
      cv.setUint32(0, 0x02014b50, true);
      cv.setUint16(4, 20, true);         // version made by
      cv.setUint16(6, 20, true);         // version needed
      cv.setUint16(8, 0x0800, true);     // UTF-8 flag
      cv.setUint16(10, 0, true);         // method 0 (store)
      cv.setUint16(12, 0, true);         // mod time
      cv.setUint16(14, 0x5421, true);    // mod date
      cv.setUint32(16, crc, true);
      cv.setUint32(20, size, true);
      cv.setUint32(24, size, true);
      cv.setUint16(28, nameBytes.length, true);
      cv.setUint16(30, 0, true);         // extra len
      cv.setUint16(32, 0, true);         // comment len
      cv.setUint16(34, 0, true);         // disk number
      cv.setUint16(36, 0, true);         // internal attrs
      cv.setUint32(38, 0, true);         // external attrs
      cv.setUint32(42, offset, true);    // relative offset of local header
      cdHeader.set(nameBytes, 46);

      centralParts.push(cdHeader);
      offset += localHeader.length + dataBytes.length;
    }

    const cdStart = offset;
    let cdSize = 0;
    for (const part of centralParts) cdSize += part.length;

    // End of Central Directory (22 bytes)
    const eocd = new Uint8Array(22);
    const ev = new DataView(eocd.buffer);
    ev.setUint32(0, 0x06054b50, true);
    ev.setUint16(4, 0, true);
    ev.setUint16(6, 0, true);
    ev.setUint16(8, files.length, true);
    ev.setUint16(10, files.length, true);
    ev.setUint32(12, cdSize, true);
    ev.setUint32(16, cdStart, true);
    ev.setUint16(20, 0, true);

    return new Blob([...localParts, ...centralParts, eocd], { type: "application/zip" });
  }

  window.VhalZip = { unzip, zipStore };
})();
