"""Central settings. Edit tickers, branding, and lengths here."""
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

BRAND = "Market Pulse"            # shown on title/outro cards
CLAUDE_MODEL = "claude-opus-5-5"
VOICE = "en-US-AndrewNeural"       # any `edge-tts --list-voices` name
WORDS_PER_MINUTE = 135             # measured pace of the Edge voice incl. pauses

# Target video lengths in seconds
TARGET_SECONDS = {"recap": 180, "premarket": 180}

# Local hour (ET) each video should be published at
TARGET_HOUR = {"premarket": 8, "recap": 17}

INDICES = {
    "^GSPC": "S&P 500",
    "^DJI": "Dow Jones",
    "^IXIC": "Nasdaq",
    "^RUT": "Russell 2000",
    "^VIX": "VIX",
}

FUTURES = {
    "ES=F": "S&P 500 Futures",
    "NQ=F": "Nasdaq Futures",
    "YM=F": "Dow Futures",
    "RTY=F": "Russell Futures",
}

GLOBAL = {
    "^N225": "Nikkei 225",
    "^HSI": "Hang Seng",
    "000001.SS": "Shanghai",
    "^FTSE": "FTSE 100",
    "^GDAXI": "DAX",
    "^STOXX50E": "Euro Stoxx 50",
}

MACRO = {
    "^TNX": "10-Yr Yield",
    "DX-Y.NYB": "US Dollar",
    "CL=F": "Crude Oil",
    "GC=F": "Gold",
    "BTC-USD": "Bitcoin",
}

SECTORS = {
    "XLK": "Technology",
    "XLF": "Financials",
    "XLV": "Health Care",
    "XLY": "Cons. Discretionary",
    "XLP": "Cons. Staples",
    "XLE": "Energy",
    "XLI": "Industrials",
    "XLB": "Materials",
    "XLU": "Utilities",
    "XLRE": "Real Estate",
    "XLC": "Communication",
}

# Universe scanned for top movers / premarket movers / earnings
WATCHLIST = [
    "AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "AVGO", "BRK-B",
    "JPM", "V", "LLY", "UNH", "XOM", "MA", "COST", "HD", "PG", "JNJ", "NFLX",
    "AMD", "CRM", "ORCL", "ADBE", "WMT", "BAC", "KO", "PEP", "MRK", "ABBV",
    "CVX", "INTC", "QCOM", "TXN", "CSCO", "DIS", "NKE", "BA", "CAT", "GS",
    "MS", "PLTR", "UBER", "SHOP", "COIN", "MU", "PYPL", "SBUX", "T", "VZ",
]

NEWS_TICKERS = ["SPY", "QQQ", "^GSPC"]

# Sector of each watchlist stock (names match SECTORS values)
STOCK_SECTOR = {
    **dict.fromkeys(["AAPL", "MSFT", "NVDA", "AVGO", "AMD", "CRM", "ORCL", "ADBE", "INTC", "QCOM",
                     "TXN", "CSCO", "PLTR", "MU", "SHOP"], "Technology"),
    **dict.fromkeys(["AMZN", "TSLA", "HD", "NKE", "SBUX", "UBER"], "Cons. Discretionary"),
    **dict.fromkeys(["GOOGL", "META", "NFLX", "DIS", "T", "VZ"], "Communication"),
    **dict.fromkeys(["BRK-B", "JPM", "V", "MA", "BAC", "GS", "MS", "PYPL", "COIN"], "Financials"),
    **dict.fromkeys(["LLY", "UNH", "JNJ", "MRK", "ABBV"], "Health Care"),
    **dict.fromkeys(["XOM", "CVX"], "Energy"),
    **dict.fromkeys(["COST", "PG", "WMT", "KO", "PEP"], "Cons. Staples"),
    **dict.fromkeys(["BA", "CAT"], "Industrials"),
}
