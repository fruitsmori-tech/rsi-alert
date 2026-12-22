#!/usr/bin/env python3
"""Daily RSI(14) cross-below-30 and Bollinger Band (20, SMA, close, ±2σ)
band-cross alerts, notified via LINE Messaging API broadcast.

Run with --market jp at 16:00 JST (after the TSE close) and
--market us at 06:00 JST (after the US market close), so each run only
fetches the tickers relevant to that market.
"""
import argparse
import json
from collections import Counter
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import os
import re
import sys
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Japanese-capable fonts, tried in order (macOS locally, IPA/Noto on GitHub Actions).
plt.rcParams["font.sans-serif"] = [
    "Hiragino Sans", "Hiragino Kaku Gothic ProN", "Noto Sans CJK JP",
    "IPAGothic", "IPAexGothic", "TakaoGothic", "DejaVu Sans",
]
plt.rcParams["axes.unicode_minus"] = False
import pandas as pd
import requests
import yfinance as yf

SCRIPT_DIR = Path(__file__).resolve().parent
ENV_PATH = SCRIPT_DIR / ".env"
OUT_DIR = SCRIPT_DIR / ".out"

CHART_LOOKBACK_DAYS = 90

RSI_PERIOD = 14
RSI_THRESHOLD = 30

BB_PERIOD = 20
BB_NUM_STD = 2

MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
MACD_NEAR_CROSS_RATIO = 0.3  # histogram within 30% of its recent average magnitude

TICKERS_JP = [
    "9984.T",   # ソフトバンク
    "285A.T",   # キオクシア
    "6857.T",   # アドバンテスト
    "4062.T",   # イビデン
    "6758.T",   # ソニー
    "8035.T",   # 東京エレクトロン
    "7735.T",   # SCREEN
    "5803.T",   # フジクラ
    "8306.T",   # 三菱UFJ
    "6702.T",   # 富士通
    "1551.T",   # 1551
    "^N225",    # NI225 (日経225)
    "1306.T",   # TOPIX / 東証プライム市場指数(I0500)の代用ETF
    "2516.T",   # MOS (東証グロース市場250指数 ETF)
    "5401.T", "4107.T", "5801.T", "6954.T", "5706.T", "7203.T", "7261.T",
    "5713.T", "4063.T", "7012.T", "7832.T", "9697.T", "6460.T", "7011.T",
    "485A.T", "3692.T", "6532.T", "6701.T", "4980.T", "9766.T", "7746.T",
    "3402.T", "6323.T", "7974.T", "7433.T", "278A.T", "3103.T", "5901.T",
    "5016.T", "3110.T", "1963.T", "6301.T", "7272.T", "5844.T", "4502.T",
    "4568.T", "8411.T", "9983.T", "7550.T", "2702.T", "3563.T", "4443.T",
    "6762.T", "6981.T", "5333.T", "6501.T", "6674.T", "7014.T", "8031.T",
    "6269.T", "7003.T", "9104.T", "1605.T", "7267.T",
    "3498.T", "7013.T", "6861.T", "6098.T", "8001.T", "8053.T", "8002.T",
    "6146.T", "3863.T", "3864.T", "7912.T", "7751.T", "8766.T", "9031.T",
    "9042.T", "9021.T", "9684.T", "3156.T", "6254.T", "3436.T", "4704.T",
    "4519.T", "4202.T", "4506.T", "5726.T", "6330.T", "3431.T", "5711.T",
    "215A.T",
    "6504.T", "1942.T", "5805.T", "6507.T", "6960.T", "7564.T", "6324.T",
    "9602.T", "4816.T", "6855.T", "7936.T", "4004.T", "6752.T",
    "6971.T", "4307.T", "4188.T", "3407.T", "4204.T",
    "1311.T", "1319.T", "1321.T", "1357.T", "1472.T", "1480.T", "1489.T",
    "1570.T", "1571.T", "1577.T", "1591.T", "159A.T",
    "1615.T", "1617.T", "1618.T", "1619.T", "1620.T", "1621.T", "1622.T",
    "1623.T", "1624.T", "1625.T", "1626.T", "1627.T", "1628.T", "1629.T",
    "1630.T", "1631.T", "1632.T", "1633.T",
    "200A.T", "2083.T", "2084.T", "586A.T", "605A.T",
    "8706.T", "7947.T", "9433.T", "5108.T", "9101.T", "3197.T", "4385.T",
    "1911.T", "1801.T", "141A.T", "4523.T", "7581.T", "3549.T", "7741.T",
    "8697.T", "4768.T", "3697.T", "3003.T", "338A.T",
    "8088.T", "6963.T", "6902.T", "8136.T", "6875.T", "9201.T", "9202.T",
    "8801.T", "6232.T", "8591.T", "8802.T", "1925.T", "6622.T", "6730.T",
    "3289.T", "8830.T", "3231.T", "1928.T", "1812.T", "1802.T", "9364.T",
    "1833.T", "1885.T", "1803.T", "1719.T", "6326.T", "6361.T", "5332.T",
    "1944.T", "7911.T", "3659.T", "9024.T", "9616.T", "9708.T",
    "4478.T",
    "593A.T",
    "5929.T", "8058.T", "9468.T",
    "6890.T", "2160.T",
    "581A.T",
    "9301.T",
    "9989.T", "4272.T", "3941.T", "5187.T", "8593.T", "2502.T", "7270.T", "3092.T", "1878.T",
    "2768.T", "5344.T", "4368.T", "2002.T", "5885.T", "6668.T", "6302.T",
    "1950.T", "6503.T", "6023.T", "6506.T", "7102.T", "5243.T", "6305.T",
    "6586.T", "6999.T", "4187.T", "6315.T", "9735.T", "6328.T", "1980.T", "5019.T",
    "1662.T", "2705.T", "4588.T", "4461.T", "6227.T", "4633.T", "6368.T", "6140.T",
]

JP_NAMES = {
    "9984.T": "ソフトバンクグループ",
    "285A.T": "Kioxiaホールディングス",
    "6857.T": "アドバンテスト",
    "4062.T": "イビデン",
    "6758.T": "ソニーグループ",
    "8035.T": "東京エレクトロン",
    "7735.T": "SCREENホールディングス",
    "5803.T": "フジクラ",
    "8306.T": "三菱UFJフィナンシャル・グループ",
    "6702.T": "富士通",
    "1551.T": "東証スタンダードTOP20 ETF",
    "^N225": "日経225",
    "1306.T": "TOPIX ETF",
    "2516.T": "東証グロース250 ETF",
    "5401.T": "日本製鉄",
    "4107.T": "伊勢化学工業",
    "5801.T": "古河電気工業",
    "6954.T": "ファナック",
    "5706.T": "三井金属鉱業",
    "7203.T": "トヨタ自動車",
    "7261.T": "マツダ",
    "5713.T": "住友金属鉱山",
    "4063.T": "信越化学工業",
    "7012.T": "川崎重工業",
    "7832.T": "バンダイナムコホールディングス",
    "9697.T": "カプコン",
    "6460.T": "セガサミーホールディングス",
    "7011.T": "三菱重工業",
    "485A.T": "PowerX",
    "3692.T": "FFRIセキュリティ",
    "6532.T": "ベイカレント",
    "6701.T": "NEC",
    "4980.T": "デクセリアルズ",
    "9766.T": "コナミグループ",
    "7746.T": "岡本硝子",
    "3402.T": "東レ",
    "6323.T": "ローツェ",
    "7974.T": "任天堂",
    "7433.T": "伯東",
    "278A.T": "テラドローン",
    "3103.T": "ユニチカ",
    "5901.T": "東洋製罐グループホールディングス",
    "5016.T": "JX金属",
    "3110.T": "日東紡績",
    "1963.T": "日揮ホールディングス",
    "6301.T": "コマツ",
    "7272.T": "ヤマハ発動機",
    "5844.T": "京都フィナンシャルグループ",
    "4502.T": "武田薬品工業",
    "4568.T": "第一三共",
    "8411.T": "みずほフィナンシャルグループ",
    "9983.T": "ファーストリテイリング",
    "7550.T": "ゼンショーホールディングス",
    "2702.T": "日本マクドナルドホールディングス",
    "3563.T": "フード&ライフカンパニーズ",
    "4443.T": "Sansan",
    "6762.T": "TDK",
    "6981.T": "村田製作所",
    "5333.T": "日本ガイシ",
    "6501.T": "日立製作所",
    "6674.T": "GSユアサ",
    "7014.T": "名村造船所",
    "8031.T": "三井物産",
    "6269.T": "MODEC",
    "7003.T": "三井E&S",
    "9104.T": "商船三井",
    "1605.T": "INPEX",
    "7267.T": "本田技研工業",
    "3498.T": "霞ヶ関キャピタル",
    "7013.T": "IHI",
    "6861.T": "キーエンス",
    "6098.T": "リクルートホールディングス",
    "8001.T": "伊藤忠商事",
    "8053.T": "住友商事",
    "8002.T": "丸紅",
    "6146.T": "ディスコ",
    "3863.T": "日本製紙",
    "3864.T": "三菱製紙",
    "7912.T": "大日本印刷",
    "7751.T": "キヤノン",
    "8766.T": "東京海上ホールディングス",
    "9031.T": "西日本鉄道",
    "9042.T": "阪急阪神ホールディングス",
    "9021.T": "西日本旅客鉄道",
    "9684.T": "スクウェア・エニックス・ホールディングス",
    "3156.T": "レスター",
    "6254.T": "野村マイクロ・サイエンス",
    "3436.T": "SUMCO",
    "4704.T": "トレンドマイクロ",
    "4519.T": "中外製薬",
    "4202.T": "ダイセル",
    "4506.T": "住友ファーマ",
    "5726.T": "大阪チタニウムテクノロジーズ",
    "6330.T": "東洋エンジニアリング",
    "3431.T": "宮地エンジニアリンググループ",
    "5711.T": "三菱マテリアル",
    "215A.T": "タイミー",
    "6504.T": "富士電機",
    "1942.T": "関電工",
    "5805.T": "SWCC",
    "6507.T": "シンフォニアテクノロジー",
    "6960.T": "フクダ電子",
    "7564.T": "ワークマン",
    "6324.T": "ハーモニックドライブシステムズ",
    "9602.T": "東宝",
    "4816.T": "東映アニメーション",
    "6855.T": "日本電子材料",
    "7936.T": "アシックス",
    "4004.T": "レゾナック",
    "6752.T": "パナソニックホールディングス",
    "6971.T": "京セラ",
    "4307.T": "野村総合研究所",
    "4188.T": "三菱ケミカルグループ",
    "3407.T": "旭化成",
    "4204.T": "積水化学工業",
    "1311.T": "TOPIX Core30 ETF",
    "1319.T": "日経300 ETF",
    "1321.T": "日経225 ETF",
    "1357.T": "日経225ダブルインバース ETF",
    "1472.T": "JPX日経400ダブルインバース ETF",
    "1480.T": "野村企業価値配分指数 ETF",
    "1489.T": "日経平均高配当株50 ETF",
    "1570.T": "日経225レバレッジ ETF",
    "1571.T": "日経225インバース ETF",
    "1577.T": "野村日本株高配当70 ETF",
    "1591.T": "JPX日経400 ETF",
    "159A.T": "JPXプライム150 ETF",
    "1615.T": "TOPIX銀行業 ETF",
    "1617.T": "TOPIX-17 食品 ETF",
    "1618.T": "TOPIX-17 エネルギー資源 ETF",
    "1619.T": "TOPIX-17 建設・資材 ETF",
    "1620.T": "TOPIX-17 素材・化学 ETF",
    "1621.T": "TOPIX-17 医薬品 ETF",
    "1622.T": "TOPIX-17 自動車・輸送機 ETF",
    "1623.T": "TOPIX-17 鉄鋼・非鉄 ETF",
    "1624.T": "TOPIX-17 機械 ETF",
    "1625.T": "TOPIX-17 電機・精密 ETF",
    "1626.T": "TOPIX-17 情報通信・サービスその他 ETF",
    "1627.T": "TOPIX-17 電力・ガス ETF",
    "1628.T": "TOPIX-17 運輸・物流 ETF",
    "1629.T": "TOPIX-17 商社・卸売 ETF",
    "1630.T": "TOPIX-17 小売 ETF",
    "1631.T": "TOPIX-17 銀行 ETF",
    "1632.T": "TOPIX-17 金融(除く銀行) ETF",
    "1633.T": "TOPIX-17 不動産 ETF",
    "200A.T": "日経半導体株指数 ETF",
    "2083.T": "日本成長株アクティブ ETF",
    "2084.T": "日本高配当株アクティブ ETF",
    "586A.T": "日経日本エンタメコンテンツ株指数 ETF",
    "605A.T": "日本株政策重視 ETF",
    "8706.T": "極東証券",
    "7947.T": "エフピコ",
    "9433.T": "KDDI",
    "5108.T": "ブリヂストン",
    "9101.T": "日本郵船",
    "3197.T": "すかいらーくホールディングス",
    "4385.T": "メルカリ",
    "005930.KS": "サムスン電子",
    "000660.KS": "SKハイニックス",
    "000270.KS": "起亜",
    "005380.KS": "現代自動車",
    "^KS11": "KOSPI",
    "2768.T": "双日",
    "5344.T": "MARUWA",
    "4368.T": "扶桑化学工業",
    "2002.T": "日清製粉グループ本社",
    "5885.T": "ジーデップ・アドバンス",
    "6668.T": "アドテック プラズマ テクノロジー",
    "6302.T": "住友重機械工業",
    "1950.T": "日本電設工業",
    "6503.T": "三菱電機",
    "6023.T": "ダイハツインフィニアース",
    "6506.T": "安川電機",
    "7102.T": "日本車輌製造",
    "5243.T": "note",
    "6305.T": "日立建機",
    "6315.T": "TOWA",
    "9735.T": "セコム",
    "6328.T": "荏原実業",
    "1980.T": "ダイダン",
    "5019.T": "出光興産",
    "1662.T": "石油資源開発",
    "2705.T": "大戸屋ホールディングス",
    "4588.T": "オンコリスバイオファーマ",
    "4461.T": "第一工業製薬",
    "6227.T": "AIメカテック",
    "4633.T": "サカタインクス",
    "6368.T": "オルガノ",
    "6140.T": "旭ダイヤモンド工業",
    "6586.T": "マキタ",
    "6999.T": "KOA",
    "4187.T": "大阪有機化学工業",
    "1911.T": "住友林業",
    "1801.T": "大成建設",
    "141A.T": "トライアルホールディングス",
    "4523.T": "エーザイ",
    "7581.T": "サイゼリヤ",
    "3549.T": "クスリのアオキホールディングス",
    "7741.T": "HOYA",
    "8697.T": "日本取引所グループ",
    "4768.T": "大塚商会",
    "3697.T": "SHIFT",
    "3003.T": "ヒューリック",
    "338A.T": "ZenmuTech",
    "8088.T": "岩谷産業",
    "6963.T": "ローム",
    "6902.T": "デンソー",
    "8136.T": "サンリオ",
    "6875.T": "メガチップス",
    "9201.T": "日本航空",
    "9202.T": "ANAホールディングス",
    "8801.T": "三井不動産",
    "6232.T": "ACSL",
    "8591.T": "オリックス",
    "8802.T": "三菱地所",
    "1925.T": "大和ハウス工業",
    "6622.T": "ダイヘン",
    "6730.T": "アクセル",
    "3289.T": "東急不動産ホールディングス",
    "8830.T": "住友不動産",
    "3231.T": "野村不動産ホールディングス",
    "1928.T": "積水ハウス",
    "1812.T": "鹿島建設",
    "1802.T": "大林組",
    "9364.T": "上組",
    "1833.T": "奥村組",
    "1885.T": "東亜建設工業",
    "1803.T": "清水建設",
    "1719.T": "安藤・間",
    "6326.T": "クボタ",
    "6361.T": "荏原製作所",
    "5332.T": "TOTO",
    "1944.T": "きんでん",
    "7911.T": "TOPPANホールディングス",
    "3659.T": "ネクソン",
    "9024.T": "西武ホールディングス",
    "9616.T": "共立メンテナンス",
    "9708.T": "帝国ホテル",
    "4478.T": "フリー",
    "593A.T": "ティアフォー",
    "5929.T": "三和ホールディングス",
    "8058.T": "三菱商事",
    "9468.T": "KADOKAWA",
    "6890.T": "フェローテックホールディングス",
    "2160.T": "ジーエヌアイグループ",
    "581A.T": "GO",
    "9301.T": "三菱倉庫",
    "9989.T": "サンドラッグ",
    "4272.T": "日本化薬",
    "3941.T": "レンゴー",
    "5187.T": "クリエイトメディック",
    "8593.T": "三菱HCキャピタル",
    "2502.T": "アサヒグループホールディングス",
    "7270.T": "SUBARU",
    "3092.T": "ZOZO",
    "1878.T": "大東建託",
}


def display_name(ticker: str) -> str:
    name = JP_NAMES.get(ticker)
    return f"{name}({ticker})" if name else ticker


TICKERS_US = [
    "BTC-USD",
    "MSTR", "GEMI", "NVDA", "MRVL", "TER", "INTC", "TSM", "ARM",
    "ASML", "TSLA", "ORCL", "LITE", "SNDK", "SKHY", "005930.KS",
    "MU", "CAT", "QCOM", "XOM", "CVX", "FORM", "GEV", "BAC", "CRM",
    "^GSPC",      # SP500
    "^SOX",       # SOX
    "^DJI",       # DJI
    "^NDX",       # NAS100
    "^RUT",       # RUT
    "^HSI",       # HSI
    "^KS11",      # KOSPI
    "^GDAXI",     # DAX
    "GC=F",       # GOLD
    "SI=F",       # SILVER
    "PL=F",       # XPTUSD
    "HG=F",       # COPPER
    "CL=F",       # USOIL (CL1!と同一のため一本化)
    "ETH-USD",    # ETHUSD
    "^STOXX50E",  # ESXEUR
    "AVGO", "AMAT", "LRCX", "TXN", "RMBS", "VOOG", "VOOV",
    "LMT", "BA", "LHX", "OXY", "CRWV", "IBM", "GOOG", "NFLX", "AMZN",
    "META", "MSFT", "AAPL", "PLTR", "SCCO", "ERO", "BKSY", "SPCX",
    "AREC", "USAR", "IPX", "COIN", "CLSK", "MARA", "PM", "MO", "BTI",
    "PFE", "LLY", "MRNA", "JNJ",
    "U", "PINS", "RXRX", "ABSI", "QQQ",
    "H", "IHG", "HLT", "MAR",
]

TICKERS_KR = [
    "005930.KS",  # サムスン電子
    "000660.KS",  # SKハイニックス
    "000270.KS",  # 起亜
    "005380.KS",  # 現代自動車
    "^KS11",      # KOSPI
]

MARKETS = {
    "jp": ("日本株", TICKERS_JP),
    "us": ("米国株・指数・コモディティ", TICKERS_US),
    "kr": ("韓国株", TICKERS_KR),
    "crypto": ("暗号資産", ["BTC-USD", "ETH-USD"]),
}


def load_env() -> dict:
    env = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    # Environment variables (e.g. GitHub Actions secrets) take precedence over .env.
    for key in ("LINE_CHANNEL_ACCESS_TOKEN", "IMGBB_API_KEY", "DISCORD_WEBHOOK_URL"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    return env


def _load_line_credentials(env: dict):
    token = env.get("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    imgbb_key = env.get("IMGBB_API_KEY", "").strip()
    if not token:
        sys.exit("LINE_CHANNEL_ACCESS_TOKEN missing (set in .env or as an environment variable)")
    if not imgbb_key:
        sys.exit("IMGBB_API_KEY missing (set in .env or as an environment variable)")
    try:
        token.encode("ascii")
    except UnicodeEncodeError as e:
        bad = [f"U+{ord(c):04X}" for c in token if ord(c) > 127]
        sys.exit(
            f"LINE_CHANNEL_ACCESS_TOKEN contains non-ASCII characters (length={len(token)}, "
            f"offending codepoints={bad[:5]}). The secret value is likely corrupted by copy-paste "
            f"(stray whitespace, smart quotes, or zero-width characters) — re-copy it directly from "
            f"the LINE Developers console and re-save the secret. Original error: {e}"
        )
    if len(token) < 100:
        sys.exit(
            f"LINE_CHANNEL_ACCESS_TOKEN looks too short (length={len(token)}; a real long-lived "
            f"channel access token is normally 100+ characters). You likely copied the wrong text "
            f"(a label instead of the token value) — re-copy it from the LINE Developers console "
            f"'Messaging API' tab, 'Channel access token (long-lived)' field, and re-save the secret."
        )
    try:
        imgbb_key.encode("ascii")
    except UnicodeEncodeError as e:
        bad = [f"U+{ord(c):04X}" for c in imgbb_key if ord(c) > 127]
        sys.exit(
            f"IMGBB_API_KEY contains non-ASCII characters (length={len(imgbb_key)}, "
            f"offending codepoints={bad[:5]}). You likely copied the wrong text (a label instead "
            f"of the key value) — re-copy it from api.imgbb.com and re-save the secret. "
            f"Original error: {e}"
        )
    if len(imgbb_key) != 32:
        sys.exit(
            f"IMGBB_API_KEY looks wrong (length={len(imgbb_key)}; a real imgbb API key is exactly "
            f"32 hex characters). You likely copied the wrong text — re-copy it from api.imgbb.com "
            f"and re-save the secret."
        )
    return token, imgbb_key


def compute_rsi(close: pd.Series, period: int = RSI_PERIOD) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def compute_bbands(close: pd.Series, period: int = BB_PERIOD, num_std: float = BB_NUM_STD):
    sma = close.rolling(period).mean()
    std = close.rolling(period).std(ddof=0)
    upper = sma + num_std * std
    lower = sma - num_std * std
    return upper, lower


def compute_macd(close: pd.Series, fast: int = MACD_FAST, slow: int = MACD_SLOW, signal: int = MACD_SIGNAL):
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    hist = macd_line - signal_line
    return macd_line, signal_line, hist


# Yahoo sometimes answers a request with an older snapshot of a ticker's history (seen from GitHub's
# runners: the same ticker returns bars up to the latest session from a laptop but stops days or
# weeks earlier on the runner). Each attempt asks Yahoo in a different way, so a retry can land on a
# fresh response.
YF_ATTEMPTS = (
    "download-1y", "history-1y", "download-2y", "download-dated", "merge-1mo", "merge-5d",
    "yahoo-jp", "kabutan",
)
FETCH_ATTEMPT = {}  # ticker -> index in YF_ATTEMPTS that produced the data used


YAHOO_JP_HISTORY = "https://finance.yahoo.co.jp/quote/{sym}/history"
YAHOO_JP_SYMBOL = re.compile(r"^([A-Z]{1,5}|\d{3}[0-9A-Z]\.T)$")  # US tickers and TSE codes only
YAHOO_JP_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


def fetch_yahoo_jp_recent(ticker: str, days: int = 100) -> pd.DataFrame:
    """Recent daily bars from Yahoo! Finance Japan's history table (adjusted close)."""
    if not YAHOO_JP_SYMBOL.match(ticker):
        raise ValueError("not covered by Yahoo! Finance Japan")
    end = datetime.now() + timedelta(days=1)
    start = end - timedelta(days=days)
    rows = {}
    for page in range(1, 8):
        resp = requests.get(
            YAHOO_JP_HISTORY.format(sym=ticker),
            params={
                "from": start.strftime("%Y%m%d"), "to": end.strftime("%Y%m%d"),
                "timeFrame": "d", "page": page,
            },
            headers={"User-Agent": YAHOO_JP_UA}, timeout=30,
        )
        resp.raise_for_status()
        found = 0
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", resp.text, re.S):
            cells = [
                re.sub(r"<[^>]+>", "", c).strip()
                for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)
            ]
            if len(cells) < 6 or not re.match(r"^\d{4}/\d{1,2}/\d{1,2}$", cells[0]):
                continue
            try:
                close = float(cells[6 if len(cells) > 6 else 4].replace(",", ""))
            except ValueError:
                try:
                    close = float(cells[4].replace(",", ""))
                except ValueError:
                    continue
            rows[pd.to_datetime(cells[0], format="%Y/%m/%d")] = close
            found += 1
        if not found:
            break
        time.sleep(0.3)
    if not rows:
        raise ValueError("no rows from Yahoo! Finance Japan")
    return pd.DataFrame({"Close": pd.Series(rows)}).sort_index()


KABUTAN_US = "https://us.kabutan.jp/stocks/{sym}/historical_prices"
KABUTAN_JP = "https://kabutan.jp/stock/kabuka"


def fetch_kabutan_recent(ticker: str) -> pd.DataFrame:
    """Recent daily bars from Kabutan (US stocks and TSE codes), newest first on the page."""
    if not YAHOO_JP_SYMBOL.match(ticker):
        raise ValueError("not covered by Kabutan")
    if ticker.endswith(".T"):
        resp = requests.get(
            KABUTAN_JP, params={"code": ticker[:-2]}, headers={"User-Agent": YAHOO_JP_UA}, timeout=30
        )
    else:
        resp = requests.get(
            KABUTAN_US.format(sym=ticker), headers={"User-Agent": YAHOO_JP_UA}, timeout=30
        )
    resp.raise_for_status()
    rows = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", resp.text, re.S):
        cells = [
            re.sub(r"<[^>]+>", "", c).strip()
            for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S)
        ]
        if len(cells) < 5 or not re.match(r"^\d{2}/\d{1,2}/\d{1,2}$", cells[0]):
            continue
        try:
            rows[pd.to_datetime(cells[0], format="%y/%m/%d")] = float(cells[4].replace(",", ""))
        except ValueError:
            continue
    if not rows:
        raise ValueError("no rows from Kabutan")
    return pd.DataFrame({"Close": pd.Series(rows)}).sort_index()


def overlay_recent(base: pd.DataFrame, recent: pd.DataFrame) -> pd.DataFrame:
    if isinstance(base.columns, pd.MultiIndex):
        base.columns = base.columns.get_level_values(0)
    if base.index.tz is not None:
        base.index = base.index.tz_localize(None)
    recent = recent.dropna(subset=["Close"])
    return pd.concat([base[~base.index.isin(recent.index)], recent]).sort_index()


def fill_missing_from(base: pd.DataFrame, extra: pd.DataFrame) -> pd.DataFrame:
    """Add the sessions Yahoo's API lacks from another source.

    Recent bars from the other source are on today's price basis, like Yahoo's split-adjusted
    history, so they are appended as they are (older rows there may be unadjusted and are never used).
    A jump of more than 50% at the seam means the two bases differ (e.g. a split inside the gap).
    """
    if isinstance(base.columns, pd.MultiIndex):
        base.columns = base.columns.get_level_values(0)
    if base.index.tz is not None:
        base.index = base.index.tz_localize(None)
    close = base["Close"].dropna()
    if len(close) < max(RSI_PERIOD, BB_PERIOD) + 2:  # Yahoo's API has (almost) no history for it
        return pd.DataFrame({"Close": extra["Close"]})
    missing = extra["Close"][~extra.index.isin(close.index) & (extra.index > close.index[-1])]
    if len(missing) and abs(float(missing.iloc[0]) / float(close.iloc[-1]) - 1) > 0.5:
        raise ValueError("price basis differs between sources")
    return pd.DataFrame({"Close": pd.concat([close, missing]).sort_index()})


def download_daily(ticker: str, attempt: int = 0):
    if attempt == 0:
        return yf.download(ticker, period="1y", interval="1d", progress=False, auto_adjust=True)
    if attempt == 1:
        return yf.Ticker(ticker).history(period="1y", interval="1d", auto_adjust=True)
    if attempt == 2:
        return yf.download(ticker, period="2y", interval="1d", progress=False, auto_adjust=True)
    if attempt == 3:
        start = (datetime.now() - timedelta(days=400)).strftime("%Y-%m-%d")
        end = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%d")
        return yf.download(ticker, start=start, end=end, interval="1d", progress=False, auto_adjust=True)
    base = yf.download(ticker, period="1y", interval="1d", progress=False, auto_adjust=True)
    if attempt == 6:
        # Yahoo! Finance Japan serves complete recent bars when Yahoo's API answers with gaps.
        return fill_missing_from(base, fetch_yahoo_jp_recent(ticker))
    if attempt == 7:
        return fill_missing_from(base, fetch_kabutan_recent(ticker))
    # Long-range responses can carry gaps (missing sessions, a trailing row with an empty close);
    # short-range ones are served separately, so overlay the recent bars on the 1y history.
    period = "1mo" if attempt == 4 else "5d"
    recent = yf.download(ticker, period=period, interval="1d", progress=False, auto_adjust=True)
    if isinstance(recent.columns, pd.MultiIndex):
        recent.columns = recent.columns.get_level_values(0)
    return overlay_recent(base, recent)


def check_ticker(ticker: str, attempt: int = 0):
    try:
        df = download_daily(ticker, attempt)
    except Exception as e:
        return None, f"{ticker}: fetch error ({e})"
    min_bars = max(RSI_PERIOD, BB_PERIOD) + 2
    if df is None or df.empty or len(df) < min_bars:
        return None, f"{ticker}: insufficient data"
    raw_last = df.index[-1].strftime("%Y-%m-%d")
    close = df["Close"].dropna()
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    dropped = len(df) - len(close)
    FETCH_ATTEMPT[ticker] = attempt

    rsi = compute_rsi(close)
    upper, lower = compute_bbands(close)
    _, _, hist = compute_macd(close)
    if (
        len(rsi) < 2 or pd.isna(rsi.iloc[-1]) or pd.isna(rsi.iloc[-2])
        or pd.isna(upper.iloc[-1]) or pd.isna(upper.iloc[-2])
        or len(hist) < 3 or pd.isna(hist.iloc[-1]) or pd.isna(hist.iloc[-2])
    ):
        return None, f"{ticker}: insufficient indicator data"

    prev_rsi, curr_rsi = float(rsi.iloc[-2]), float(rsi.iloc[-1])
    prev_close, curr_close = float(close.iloc[-2]), float(close.iloc[-1])
    prev_upper, curr_upper = float(upper.iloc[-2]), float(upper.iloc[-1])
    prev_lower, curr_lower = float(lower.iloc[-2]), float(lower.iloc[-1])
    prev_hist, curr_hist = float(hist.iloc[-2]), float(hist.iloc[-1])

    # Guard against transient data-provider glitches (e.g. a stock split whose
    # price-scale adjustment hasn't fully propagated yet), which can otherwise
    # produce a spurious band-cross signal. Two independent checks:
    sigma = (curr_upper - curr_lower) / (2 * BB_NUM_STD)
    if curr_close > 0 and sigma / curr_close < 0.001:
        return None, f"{ticker}: anomalous data (suspiciously flat volatility, sigma={sigma:.4f})"
    if prev_close > 0 and abs(curr_close / prev_close - 1) > 0.5:
        pct = (curr_close / prev_close - 1) * 100
        return None, (
            f"{ticker}: anomalous data (price jumped {pct:.0f}% day-over-day, "
            f"likely a stock split or data glitch)"
        )

    rsi_crossed_down = prev_rsi >= RSI_THRESHOLD and curr_rsi < RSI_THRESHOLD
    bb_crossed_up = prev_close <= prev_upper and curr_close > curr_upper
    bb_crossed_down = prev_close >= prev_lower and curr_close < curr_lower
    below_lower_now = curr_close < curr_lower
    above_upper_now = curr_close > curr_upper

    macd_golden_cross = prev_hist <= 0 and curr_hist > 0
    hist_scale = float(hist.iloc[-20:].abs().mean())
    macd_near_cross = (
        not macd_golden_cross
        and curr_hist < 0
        and curr_hist > prev_hist
        and hist_scale > 0
        and abs(curr_hist) < MACD_NEAR_CROSS_RATIO * hist_scale
    )

    return {
        "ticker": ticker,
        "date": close.index[-1].strftime("%Y-%m-%d"),
        "raw_last": raw_last,
        "dropped": dropped,
        "attempt": attempt,
        "prev_rsi": round(prev_rsi, 1),
        "curr_rsi": round(curr_rsi, 1),
        "close": round(curr_close, 2),
        "upper": round(curr_upper, 2),
        "lower": round(curr_lower, 2),
        "rsi_crossed_down": rsi_crossed_down,
        "bb_crossed_up": bb_crossed_up,
        "bb_crossed_down": bb_crossed_down,
        "below_lower_now": below_lower_now,
        "above_upper_now": above_upper_now,
        "macd_golden_cross": macd_golden_cross,
        "macd_near_cross": macd_near_cross,
    }, None


def render_chart(ticker: str, out_path: Path, lookback: int = CHART_LOOKBACK_DAYS):
    df = download_daily(ticker, FETCH_ATTEMPT.get(ticker, 0))
    close = df["Close"].dropna()
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]

    rsi = compute_rsi(close)
    sma = close.rolling(BB_PERIOD).mean()
    upper, lower = compute_bbands(close)
    macd_line, signal_line, hist = compute_macd(close)

    c, s, u, l, r, m, sg, h = (
        x.iloc[-lookback:] for x in (close, sma, upper, lower, rsi, macd_line, signal_line, hist)
    )

    fig, (ax1, ax2, ax3) = plt.subplots(
        3, 1, figsize=(8, 8), sharex=True, gridspec_kw={"height_ratios": [3, 1, 1]}
    )
    ax1.plot(c.index, c.values, label="Close", color="#1f77b4")
    ax1.plot(s.index, s.values, label="SMA20", color="#888888", linewidth=1)
    ax1.plot(u.index, u.values, label="+2σ", color="#d62728", linewidth=1)
    ax1.plot(l.index, l.values, label="-2σ", color="#2ca02c", linewidth=1)
    ax1.fill_between(c.index, l.values, u.values, color="#cccccc", alpha=0.2)
    ax1.set_title(display_name(ticker))
    ax1.legend(loc="upper left", fontsize=8)
    ax1.grid(alpha=0.3)

    ax2.plot(r.index, r.values, color="#9467bd", label="RSI(14)")
    ax2.axhline(30, color="#d62728", linewidth=1, linestyle="--")
    ax2.axhline(70, color="#2ca02c", linewidth=1, linestyle="--")
    ax2.set_ylim(0, 100)
    ax2.grid(alpha=0.3)

    bar_colors = ["#2ca02c" if v >= 0 else "#d62728" for v in h.values]
    ax3.bar(h.index, h.values, color=bar_colors, width=1.0, label="MACD hist")
    ax3.plot(m.index, m.values, color="#1f77b4", linewidth=1, label="MACD")
    ax3.plot(sg.index, sg.values, color="#ff7f0e", linewidth=1, label="Signal")
    ax3.axhline(0, color="#888888", linewidth=0.8)
    ax3.legend(loc="upper left", fontsize=7)
    ax3.grid(alpha=0.3)

    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(out_path, dpi=110)
    plt.close(fig)


def load_credentials() -> dict:
    env = load_env()
    webhook = env.get("DISCORD_WEBHOOK_URL", "").strip()
    if webhook:
        if not webhook.startswith(
            ("https://discord.com/api/webhooks/", "https://discordapp.com/api/webhooks/")
        ):
            sys.exit(
                "DISCORD_WEBHOOK_URL does not look like a Discord webhook URL "
                "(expected https://discord.com/api/webhooks/...). Re-copy it from the Discord "
                "channel settings (Integrations > Webhooks) and re-save the secret."
            )
        return {"discord": webhook}
    token, imgbb_key = _load_line_credentials(env)
    return {"line_token": token, "imgbb_key": imgbb_key}


DISCORD_MAX_CONTENT = 1900  # Discord's hard limit is 2000 characters per message


def split_for_discord(message: str) -> list:
    chunks, cur = [], ""
    for line in message.split("\n"):
        line = line[:DISCORD_MAX_CONTENT]
        if cur and len(cur) + 1 + len(line) > DISCORD_MAX_CONTENT:
            chunks.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur:
        chunks.append(cur)
    return chunks


def _discord_post(url: str, **kwargs):
    for _ in range(4):
        resp = requests.post(url, timeout=30, **kwargs)
        if resp.status_code == 429:
            try:
                wait = float(resp.json().get("retry_after", 1))
            except Exception:
                wait = 1.0
            time.sleep(min(wait, 10) + 0.2)
            continue
        if not resp.ok:
            print(f"Discord error {resp.status_code}: {resp.text[:300]}", file=sys.stderr)
        resp.raise_for_status()
        return
    resp.raise_for_status()


def send_discord(url: str, message: str, png_paths: list):
    for chunk in split_for_discord(message):
        _discord_post(url, json={"content": chunk})
        time.sleep(0.5)
    for i in range(0, len(png_paths), 10):  # Discord allows 10 attachments per message
        batch = png_paths[i:i + 10]
        files = {
            f"files[{j}]": (p.name, p.read_bytes(), "image/png") for j, p in enumerate(batch)
        }
        _discord_post(url, data={"payload_json": json.dumps({"content": ""})}, files=files)
        time.sleep(0.5)


def upload_to_imgbb(api_key: str, png_path: Path) -> str:
    with open(png_path, "rb") as f:
        resp = requests.post(
            "https://api.imgbb.com/1/upload",
            params={"key": api_key},
            files={"image": f},
            timeout=30,
        )
    resp.raise_for_status()
    data = resp.json()
    if not data.get("success"):
        raise RuntimeError(f"imgbb upload failed: {data}")
    return data["data"]["url"]


def send_line_messages(token: str, messages: list):
    # LINE allows at most 5 message objects per broadcast call.
    for i in range(0, len(messages), 5):
        chunk = messages[i:i + 5]
        resp = requests.post(
            "https://api.line.me/v2/bot/message/broadcast",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json={"messages": chunk},
            timeout=15,
        )
        if not resp.ok:
            print(f"LINE error {resp.status_code}: {resp.text[:300]}", file=sys.stderr)
        resp.raise_for_status()


def render_charts(market: str, hit_tickers: list) -> list:
    OUT_DIR.mkdir(exist_ok=True)
    paths = []
    for ticker in hit_tickers:
        safe = "".join(c if c.isalnum() else "_" for c in ticker)
        png_path = OUT_DIR / f"{market}_{safe}.png"
        try:
            render_chart(ticker, png_path)
            paths.append(png_path)
        except Exception as e:
            print(f"chart error for {ticker}: {e}", file=sys.stderr)
    return paths


def notify(creds: dict, market: str, message: str, hit_tickers: list):
    print(message)
    if not creds:
        print("(not sent: notifications only go out from GitHub Actions; pass --send to override)")
        return
    paths = render_charts(market, hit_tickers) if hit_tickers else []
    if creds.get("discord"):
        send_discord(creds["discord"], message, paths)
        return
    image_urls = []
    for png_path in paths:
        try:
            image_urls.append(upload_to_imgbb(creds["imgbb_key"], png_path))
        except Exception as e:
            print(f"upload error for {png_path.name}: {e}", file=sys.stderr)
    messages = [{"type": "text", "text": message}]
    for url in image_urls:
        messages.append({"type": "image", "originalContentUrl": url, "previewImageUrl": url})
    send_line_messages(creds["line_token"], messages)


def market_was_closed(market: str, dates: list) -> bool:
    """True when the latest bars are not from the session this run reports on (market holiday).

    JP reports cover today's (JST) session; the US report, run in the JST morning, covers the
    session that just closed (today's date in New York). Crypto trades every day.
    """
    zone = {"jp": "Asia/Tokyo", "kr": "Asia/Seoul", "us": "America/New_York"}.get(market)
    if not zone or not dates:
        return False
    expected = datetime.now(ZoneInfo(zone)).strftime("%Y-%m-%d")
    latest = Counter(dates).most_common(1)[0][0]
    return latest != expected


def run_market(market: str, creds: dict, midday: bool = False, force: bool = False):
    label, tickers = MARKETS[market]
    rsi_hits, bb_up_hits, bb_down_hits, errors = [], [], [], []
    candidate_hits, dip_hits, wait_hits = [], [], []
    results = []

    for ticker in tickers:
        result, err = check_ticker(ticker)
        if err:
            for attempt in range(1, len(YF_ATTEMPTS)):
                result, retry_err = check_ticker(ticker, attempt)
                if not retry_err:
                    err = None
                    break
        if err:
            errors.append(err)
            continue
        results.append(result)

    all_dates = [r["date"] for r in results]
    latest_date = Counter(all_dates).most_common(1)[0][0] if all_dates else None

    # A ticker whose last bar is older than the market's latest session (provider lag, or a
    # holiday in its own market) would re-report an old signal with old values: leave it out.
    stale = []
    if market != "crypto":
        stale = [r for r in results if r["date"] < latest_date]
        results = [r for r in results if r["date"] >= latest_date]
        still_stale = []
        for r in stale:
            t = r["ticker"]
            print(
                f"stale {t}: {YF_ATTEMPTS[r['attempt']]} last bar {r['date']} "
                f"(raw last {r['raw_last']}, NaN rows dropped {r['dropped']}), market latest {latest_date}",
                file=sys.stderr,
            )
            for attempt in range(1, len(YF_ATTEMPTS)):
                if attempt == r["attempt"]:
                    continue
                res, err = check_ticker(t, attempt)
                if err:
                    print(f"  retry {YF_ATTEMPTS[attempt]}: {err}", file=sys.stderr)
                    continue
                print(
                    f"  retry {YF_ATTEMPTS[attempt]}: last bar {res['date']} "
                    f"(raw last {res['raw_last']}, NaN rows dropped {res['dropped']})",
                    file=sys.stderr,
                )
                if res["date"] >= latest_date:
                    results.append(res)
                    break
            else:
                still_stale.append(r)
                FETCH_ATTEMPT[t] = r["attempt"]
        stale = still_stale

    for result in results:
        if result["rsi_crossed_down"]:
            rsi_hits.append(result)
        if result["bb_crossed_up"]:
            bb_up_hits.append(result)
        if result["bb_crossed_down"]:
            bb_down_hits.append(result)
        if result["bb_crossed_up"] and (result["macd_golden_cross"] or result["macd_near_cross"]):
            candidate_hits.append(result)
        if result["below_lower_now"]:
            dip_hits.append(result)
        if result["above_upper_now"]:
            wait_hits.append(result)

    if errors:
        print("Errors:\n" + "\n".join(errors), file=sys.stderr)

    if not force and market_was_closed(market, all_dates):
        print(f"{label}: market closed today (latest bars {latest_date}); nothing sent.")
        return

    any_hits = rsi_hits or bb_up_hits or bb_down_hits or candidate_hits or dip_hits or wait_hits
    if midday and market == "kr":  # KRX has no lunch break: this is the session so far
        lines = [f"【12時時点BBチェック：{label}】", f"{latest_date or '?'} 日足（12時時点）"]
    elif midday:
        lines = [f"【前場引けBBチェック：{label}】", f"{latest_date or '?'} 日足（前場時点）"]
    else:
        lines = [f"【BB日足チェック：{label}】", f"{latest_date or '?'} 日足"]

    if rsi_hits:
        lines.append("👀RSI(14)30割れ")
        for h in rsi_hits:
            lines.append(f"{display_name(h['ticker'])}: RSI {h['prev_rsi']} → {h['curr_rsi']} (終値 {h['close']})")
    if bb_up_hits:
        lines.append("📈ボリンジャーバンド+2σ上抜け")
        for h in bb_up_hits:
            lines.append(f"{display_name(h['ticker'])}: 終値 {h['close']} > 上限 {h['upper']}")
    if bb_down_hits:
        lines.append("📉ボリンジャーバンド-2σ下抜け")
        for h in bb_down_hits:
            lines.append(f"{display_name(h['ticker'])}: 終値 {h['close']} < 下限 {h['lower']}")
    if candidate_hits:
        lines.append("🌟 有力銘柄候補（BB+2σ上抜け×MACD）")
        for h in candidate_hits:
            tag = "ゴールデンクロス" if h["macd_golden_cross"] else "GC接近"
            lines.append(f"{display_name(h['ticker'])}: 終値 {h['close']} (MACD{tag})")
    if dip_hits:
        lines.append("📉 BUY THE DIP候補（-2σ下抜け中）")
        for h in dip_hits:
            lines.append(f"{display_name(h['ticker'])}: 終値 {h['close']} < 下限 {h['lower']}")
    if wait_hits:
        lines.append("💫 押し目待ち候補（+2σ上抜け中）")
        for h in wait_hits:
            lines.append(f"{display_name(h['ticker'])}: 終値 {h['close']} > 上限 {h['upper']}")
    if not any_hits:
        lines.append("該当する銘柄はありませんでした。")
    if stale:
        lines.append(
            "⚠データ未更新のため除外: "
            + "、".join(f"{display_name(r['ticker'])}({r['date']})" for r in stale)
        )

    message = "\n".join(lines)

    if not any_hits:
        notify(creds, market, message, [])
        return

    hit_tickers = []
    seen = set()
    for h in rsi_hits + bb_up_hits + bb_down_hits + candidate_hits + dip_hits + wait_hits:
        if h["ticker"] not in seen:
            seen.add(h["ticker"])
            hit_tickers.append(h["ticker"])

    notify(creds, f"{market}_midday" if midday else market, message, hit_tickers)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--market", choices=sorted(MARKETS), required=True)
    parser.add_argument(
        "--midday", action="store_true",
        help="Run the JP post-morning-session report (same full report as the evening run).",
    )
    parser.add_argument(
        "--send", action="store_true",
        help="Send notifications even when not running on GitHub Actions.",
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Send even when the market was closed today (manual runs).",
    )
    args = parser.parse_args()
    if args.midday and args.market not in ("jp", "kr"):
        sys.exit("--midday is only supported with --market jp or kr")

    # Only the scheduled GitHub Actions workflow notifies, so a stray local run can never post at an
    # unscheduled time. --send forces a local notification.
    can_send = args.send or os.environ.get("GITHUB_ACTIONS") == "true"
    creds = load_credentials() if can_send else {}
    run_market(args.market, creds, midday=args.midday, force=args.force)


if __name__ == "__main__":
    main()
