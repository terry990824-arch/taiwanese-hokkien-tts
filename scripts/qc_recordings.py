#!/usr/bin/env python3
"""台語錄音驗收工具（GPT-SoVITS 閩南語前端專案）。

用途：錄音完成後，用這支檢查音質、切分句子、對齊清單，
產出 GPT-SoVITS 訓練用的 .list 草稿（需人工確認段數對齊後才可用）。

用法：
    python3 qc_recordings.py <音檔> --category A
    python3 qc_recordings.py <音檔> --sentences 1-28 --split-dir <輸出目錄>

檢查項目：
- 格式（codec / 取樣率 / 聲道 / 時長）
- peak、RMS、削波比例（>=0.999 的樣本）
- 噪音底（frame RMS 第 10 百分位）與估計 SNR
- 殘響尾巴（2026-12-14 新增，KaedeTai 樣本回聲不合格後補上）：只看句間停頓
  （>=700ms），量句尾後回到噪音底的時間（t_floor）與尾巴高出噪音底的 dB
  （tail_excess）；乾錄音 t_floor <=80ms 且 excess <=6dB，殘響明顯（>180ms
  或 >12dB）判定 FAIL 建議換房間重錄。句間停頓不足 3 個或噪音底太高時
  不判定（INSUFFICIENT），不硬判。校準：乾對照 10ms/2.1dB、強合成殘響
  150ms/21.4dB（2026-12-14 實測）
- 能量門檻切分：句內短停頓（<0.45s，含逗號停頓與 -h 尾音）合併，
  句間約 1 秒停頓切開；段數與預期句數比對，過短/過長段標記
- 判定 PASS / WARN / FAIL 並列原因（繁中）

切分輸出：32kHz mono wav，檔名 hokkien_NNN.wav（NNN=清單句號），
每段前後留 0.12s 邊距；同時寫 draft.list（path|speaker|nan|變調後台羅），
段數與句數不符時 .list 標記為未對齊、不可直接訓練。
"""
import argparse
import array
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import wave

LIST_MD = os.path.expanduser(
    "~/workspace/goals/gpt-sovits/files/hokkien-recording-list.md")
CATEGORIES = {"A": (1, 28), "B": (29, 54), "C": (55, 84), "D": (85, 110),
              "E": (111, 141), "F": (142, 151), "G": (152, 172)}
FRAME_S = 0.02          # 20ms frame
MERGE_GAP_S = 0.45      # 小於此的靜音視為句內停頓，合併
MIN_SEG_S = 0.40        # 小於此的段視為雜音（喀噠聲等），丟棄但回報
PAD_S = 0.12            # 切分邊距
SHORT_SEG_S = 1.2       # 段長低於此標記可疑
LONG_SEG_S = 10.0       # 段長高於此標記可疑（可能兩句黏在一起或重唸）


def load_sentences():
    """回傳 {句號: (漢字句, 變調後台羅)}，從清單 md 解析。"""
    text = open(LIST_MD, encoding="utf-8").read()
    out = {}
    for m in re.finditer(
            r"^(\d+)\.\s+\*\*(.+?)\*\*\s*\n\s*- 台羅（本調）：.*\n\s*- 變調後：(.+)$",
            text, re.M):
        out[int(m.group(1))] = (m.group(2).strip(), m.group(3).strip())
    return out


def probe(path):
    r = subprocess.run(
        ["ffprobe", "-v", "quiet", "-print_format", "json",
         "-show_streams", "-show_format", path],
        capture_output=True, text=True)
    data = json.loads(r.stdout)
    st = next(s for s in data["streams"] if s["codec_type"] == "audio")
    return {
        "codec": st["codec_name"],
        "sample_rate": int(st["sample_rate"]),
        "channels": int(st["channels"]),
        "duration_s": round(float(data["format"]["duration"]), 2),
    }


def decode_wav(path, rate=32000):
    """解碼成 32kHz mono 16-bit wav 暫存檔，回傳 (路徑, 樣本 array, 取樣率)。"""
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tmp.close()
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", path,
         "-ac", "1", "-ar", str(rate), "-sample_fmt", "s16", tmp.name],
        check=True)
    with wave.open(tmp.name) as w:
        sr = w.getframerate()
        frames = w.readframes(w.getnframes())
    samples = array.array("h")
    samples.frombytes(frames)
    return tmp.name, samples, sr


def db(x):
    return 20 * math.log10(x) if x > 0 else -120.0


def analyze(samples, sr):
    n = len(samples)
    peak = max((abs(s) for s in samples), default=0) / 32768.0
    clipped = sum(1 for s in samples if abs(s) >= 32735) / max(n, 1)
    frame_n = int(sr * FRAME_S)
    frame_rms = []
    for i in range(0, n - frame_n + 1, frame_n):
        seg = samples[i:i + frame_n]
        rms = math.sqrt(sum(s * s for s in seg) / len(seg)) / 32768.0
        frame_rms.append(rms)
    if not frame_rms:
        return None
    sorted_rms = sorted(frame_rms)
    noise = sorted_rms[int(len(sorted_rms) * 0.10)]
    speech_frames = [r for r in frame_rms if r > max(noise * 4, 0.002)]
    speech_rms = (math.sqrt(sum(r * r for r in speech_frames) / len(speech_frames))
                  if speech_frames else 0.0)
    overall_rms = math.sqrt(sum(r * r for r in frame_rms) / len(frame_rms))
    threshold = max(noise * 4, 0.002)
    # 切分：speech frame 連續段，合併 <MERGE_GAP_S 的間隔
    active = [r > threshold for r in frame_rms]
    raw_segs, start = [], None
    for idx, a in enumerate(active):
        if a and start is None:
            start = idx
        if not a and start is not None:
            raw_segs.append((start, idx))
            start = None
    if start is not None:
        raw_segs.append((start, len(active)))
    merge_frames = int(MERGE_GAP_S / FRAME_S)
    merged = []
    for s, e in raw_segs:
        if merged and s - merged[-1][1] <= merge_frames:
            merged[-1] = (merged[-1][0], e)
        else:
            merged.append((s, e))
    segments, dropped = [], 0
    for s, e in merged:
        dur = (e - s) * FRAME_S
        if dur < MIN_SEG_S:
            dropped += 1
            continue
        segments.append({"start_s": round(s * FRAME_S, 2),
                         "end_s": round(e * FRAME_S, 2),
                         "dur_s": round(dur, 2)})
    # 殘響尾巴量測（20ms frame 版，門檻同 reverb_metric4 校準）
    frame_db = [db(r) for r in frame_rms]
    srt = sorted(frame_db)
    def pct(q):
        return srt[min(int(len(srt) * q), len(srt) - 1)]
    speech_db = pct(0.90)
    floor_db = max(pct(0.05), speech_db - 60)
    active_r = [v > speech_db - 15 for v in frame_db]
    tfs, exs = [], []
    i = 1
    while i < len(active_r):
        if active_r[i - 1] and not active_r[i]:
            j = i
            while j < len(active_r) and not active_r[j]:
                j += 1
            if j - i >= 35:  # >=700ms 句間停頓
                win = sorted(frame_db[i + 3:min(i + 12, j)])
                if win:
                    exs.append(win[min(int(len(win) * 0.75), len(win) - 1)] - floor_db)
                tf = None
                for k in range(i, min(j, len(frame_db) - 2)):
                    if all(v < floor_db + 6 for v in frame_db[k:k + 2]):
                        tf = (k - i) * 20
                        break
                tfs.append(tf if tf is not None else (j - i) * 20)
            i = j
        else:
            i += 1
    def med(vals):
        if not vals:
            return None
        v = sorted(vals)
        return v[len(v) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) / 2
    reverb = {"n_pauses": len(tfs),
              "median_t_floor_ms": (round(med(tfs)) if tfs else None),
              "median_tail_excess_db": (round(med(exs), 1) if exs else None)}
    if len(tfs) < 3:
        reverb["verdict"] = "INSUFFICIENT"
        reverb["reason"] = "句間停頓不足 3 個，無法判定殘響"
    elif speech_db - floor_db < 25:
        reverb["verdict"] = "INSUFFICIENT"
        reverb["reason"] = "噪音底太高，殘響尾巴被噪音遮住，無法判定"
    elif reverb["median_t_floor_ms"] > 180 or reverb["median_tail_excess_db"] > 12:
        reverb["verdict"] = "FAIL"
    elif reverb["median_t_floor_ms"] > 80 or reverb["median_tail_excess_db"] > 6:
        reverb["verdict"] = "WARN"
    else:
        reverb["verdict"] = "PASS"
    return {
        "reverb": reverb,
        "peak_dbfs": round(db(peak), 1),
        "rms_dbfs": round(db(overall_rms), 1),
        "clipping_ratio": round(clipped, 5),
        "noise_floor_dbfs": round(db(noise), 1),
        "speech_rms_dbfs": round(db(speech_rms), 1),
        "snr_db_est": round(db(speech_rms) - db(max(noise, 1e-5)), 1),
        "segments": segments,
        "dropped_short_segments": dropped,
    }


def verdict(meta, a, expected_count):
    reasons, level = [], "PASS"
    if a["clipping_ratio"] > 0.001:
        level = "FAIL"
        reasons.append(f"削波比例 {a['clipping_ratio']*100:.2f}% 過高，音量太大或離手機太近")
    elif a["peak_dbfs"] > -1.0:
        level = "WARN"
        reasons.append(f"peak {a['peak_dbfs']} dBFS 太接近滿格，建議離遠一點或降音量")
    if a["peak_dbfs"] < -18:
        level = "WARN" if level == "PASS" else level
        reasons.append(f"peak {a['peak_dbfs']} dBFS 偏小，聲音太遠或太小聲")
    if a["snr_db_est"] is not None:
        if a["snr_db_est"] < 10:
            level = "FAIL"
            reasons.append(f"估計 SNR {a['snr_db_est']} dB 太低，環境噪音太大")
        elif a["snr_db_est"] < 18:
            level = "WARN" if level == "PASS" else level
            reasons.append(f"估計 SNR {a['snr_db_est']} dB 偏低，建議更安靜的房間")
    got = len(a["segments"])
    if expected_count is not None and got != expected_count:
        level = "WARN" if level == "PASS" else level
        reasons.append(f"切出 {got} 段，預期 {expected_count} 句：可能有重唸、漏唸或句間停頓太短，需人工核對")
    for i, s in enumerate(a["segments"], 1):
        if s["dur_s"] < SHORT_SEG_S:
            reasons.append(f"第 {i} 段只有 {s['dur_s']}s，疑似唸一半或雜音")
        if s["dur_s"] > LONG_SEG_S:
            reasons.append(f"第 {i} 段長達 {s['dur_s']}s，疑似兩句黏在一起或重唸")
    rv = a.get("reverb") or {}
    if rv.get("verdict") == "FAIL":
        level = "FAIL"
        reasons.append(f"殘響明顯（句尾回噪音底 {rv['median_t_floor_ms']}ms、尾巴高出噪音底 {rv['median_tail_excess_db']}dB）：訓練會把回聲學進去，建議換房間（軟裝潢多、避開浴室廚房樓梯間）重錄")
    elif rv.get("verdict") == "WARN":
        level = "WARN" if level == "PASS" else level
        reasons.append(f"輕微殘響（句尾回噪音底 {rv['median_t_floor_ms']}ms、尾巴高出噪音底 {rv['median_tail_excess_db']}dB）：可用但建議更靠近手機、選軟裝潢多的房間")
    elif rv.get("verdict") == "INSUFFICIENT":
        reasons.append(f"殘響無法判定：{rv.get('reason', '')}（句間停頓請留約 1 秒）")
    if meta["sample_rate"] < 16000:
        level = "WARN" if level == "PASS" else level
        reasons.append(f"取樣率 {meta['sample_rate']}Hz 偏低，訓練品質會受影響")
    return level, reasons


def split_segments(wav_path, segments, sentence_nums, sentences, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    aligned = len(segments) == len(sentence_nums)
    list_lines = []
    for i, seg in enumerate(segments):
        num = sentence_nums[i] if i < len(sentence_nums) else None
        name = f"hokkien_{num:03d}.wav" if num else f"hokkien_extra{i+1:02d}.wav"
        out = os.path.join(out_dir, name)
        start = max(seg["start_s"] - PAD_S, 0)
        dur = seg["dur_s"] + 2 * PAD_S
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(dur),
             "-i", wav_path, out], check=True)
        if num and num in sentences:
            list_lines.append(f"{out}|speaker|nan|{sentences[num][1]}")
    list_path = os.path.join(out_dir, "draft.list")
    with open(list_path, "w", encoding="utf-8") as f:
        if not aligned:
            f.write("# WARNING: 段數與句數不符，此清單未對齊，不可直接訓練\n")
        f.write("\n".join(list_lines) + "\n")
    return list_path, aligned


def main():
    ap = argparse.ArgumentParser(description="台語錄音驗收")
    ap.add_argument("audio")
    ap.add_argument("--category", choices=list(CATEGORIES))
    ap.add_argument("--sentences", help="句號範圍，如 1-28")
    ap.add_argument("--split-dir", help="切分輸出目錄（給了才切）")
    ap.add_argument("--json", action="store_true", help="輸出 JSON")
    args = ap.parse_args()

    if args.category:
        lo, hi = CATEGORIES[args.category]
    elif args.sentences:
        lo, hi = (int(x) for x in args.sentences.split("-"))
    else:
        lo = hi = None
    sentence_nums = list(range(lo, hi + 1)) if lo else []
    expected = len(sentence_nums) or None

    meta = probe(args.audio)
    wav_path, samples, sr = decode_wav(args.audio)
    a = analyze(samples, sr)
    level, reasons = verdict(meta, a, expected)
    result = {"file": args.audio, "meta": meta, "analysis": a,
              "expected_sentences": expected, "verdict": level,
              "reasons": reasons}
    if args.split_dir:
        sentences = load_sentences()
        list_path, aligned = split_segments(
            wav_path, a["segments"], sentence_nums, sentences, args.split_dir)
        result["split"] = {"dir": args.split_dir, "list": list_path,
                           "aligned": aligned}
    os.unlink(wav_path)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    print(f"檔案：{args.audio}")
    print(f"格式：{meta['codec']} / {meta['sample_rate']}Hz / {meta['channels']}ch / {meta['duration_s']}s")
    print(f"peak {a['peak_dbfs']} dBFS｜RMS {a['rms_dbfs']} dBFS｜削波 {a['clipping_ratio']*100:.3f}%")
    print(f"噪音底 {a['noise_floor_dbfs']} dBFS｜估計 SNR {a['snr_db_est']} dB")
    rv = a.get("reverb") or {}
    print(f"殘響：{rv.get('verdict')}（句間停頓 {rv.get('n_pauses')} 個，t_floor {rv.get('median_t_floor_ms')}ms，tail_excess {rv.get('median_tail_excess_db')}dB）")
    print(f"切出 {len(a['segments'])} 段（預期 {expected} 句），丟棄雜音段 {a['dropped_short_segments']} 段")
    for i, s in enumerate(a["segments"], 1):
        num = sentence_nums[i - 1] if i <= len(sentence_nums) else "?"
        print(f"  段{i} → 句{num}：{s['start_s']}–{s['end_s']}s（{s['dur_s']}s）")
    print(f"判定：{level}")
    for r in reasons:
        print(f"  - {r}")
    if args.split_dir:
        print(f"切分輸出：{args.split_dir}（draft.list 對齊：{result['split']['aligned']}）")


if __name__ == "__main__":
    main()
