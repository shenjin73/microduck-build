#!/usr/bin/env python3
import argparse
import array
import math
import subprocess
import sys

RATE = 48000
CHANNELS = 2
SAMPLE_BYTES = 2
FRAME_BYTES = CHANNELS * SAMPLE_BYTES
DEVICE = "plughw:CARD=aic3104,DEV=0"


def record(seconds, device):
    command = [
        "arecord", "-q", "-D", device, "-t", "raw", "-f", "S16_LE",
        "-c", str(CHANNELS), "-r", str(RATE), "-d", str(seconds),
    ]
    try:
        result = subprocess.run(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=seconds + 10, check=False,
        )
    except FileNotFoundError:
        raise RuntimeError("找不到 arecord，请安装 alsa-utils") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("录音超时；可能是音频设备被其他程序占用") from None
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(detail or f"arecord 退出码 {result.returncode}")
    return result.stdout[:len(result.stdout) // FRAME_BYTES * FRAME_BYTES]


def prepare_playback(raw, microphone_channel):
    samples = array.array("h")
    samples.frombytes(raw)
    if sys.byteorder != "little":
        samples.byteswap()
    mono = samples[microphone_channel::CHANNELS]
    stereo = array.array("h", (sample for value in mono for sample in (value, value)))
    if sys.byteorder != "little":
        stereo.byteswap()
    peak = max((abs(value) for value in mono), default=0)
    rms = math.sqrt(sum(value * value for value in mono) / max(1, len(mono)))
    return stereo.tobytes(), peak, rms


def play(raw, seconds, device):
    command = [
        "aplay", "-q", "-D", device, "-t", "raw", "-f", "S16_LE",
        "-c", str(CHANNELS), "-r", str(RATE),
    ]
    try:
        result = subprocess.run(
            command, input=raw, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            timeout=seconds + 10, check=False,
        )
    except FileNotFoundError:
        raise RuntimeError("找不到 aplay，请安装 alsa-utils") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("播放超时；可能是音频设备被其他程序占用") from None
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(detail or f"aplay 退出码 {result.returncode}")


def main():
    parser = argparse.ArgumentParser(description="用板载麦克风录音，然后通过扬声器原速回放")
    parser.add_argument("--seconds", type=int, default=10, choices=range(1, 61),
                        metavar="1-60", help="录音秒数，默认 10")
    parser.add_argument("--device", default=DEVICE, help="ALSA 采集和播放设备")
    parser.add_argument("--microphone-channel", type=int, choices=(0, 1), default=1,
                        help="0=左声道，1=右声道；当前鸭子默认右声道")
    args = parser.parse_args()

    print(f"开始录音 {args.seconds} 秒，请对麦克风说话……", flush=True)
    try:
        raw = record(args.seconds, args.device)
        if not raw:
            raise RuntimeError("没有录到音频数据；请检查麦克风及设备是否被占用")
        playback, peak, rms = prepare_playback(raw, args.microphone_channel)
        duration = len(raw) / FRAME_BYTES / RATE
        dbfs = 20 * math.log10(max(rms, 1e-6) / 32768)
        print(f"录音结束：{duration:.2f} 秒，峰值 {peak}，RMS {dbfs:.1f} dBFS", flush=True)
        if rms < 30:
            print("警告：录音接近静音，仍会继续回放", file=sys.stderr, flush=True)
        print("现在通过扬声器原速回放……", flush=True)
        play(playback, args.seconds, args.device)
    except RuntimeError as error:
        print(f"失败：{error}", file=sys.stderr, flush=True)
        print("如果提示设备忙，请先关闭 R3 监听，或停止 duck-echo 后重试。",
              file=sys.stderr, flush=True)
        return 1
    except KeyboardInterrupt:
        print("\n已取消；不播放未完成的录音。", file=sys.stderr, flush=True)
        return 130
    print("回放完成。录音未保存到文件。", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
