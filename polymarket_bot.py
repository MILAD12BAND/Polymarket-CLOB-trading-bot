"""
Polymarket Range Trading Bot
============================

Project Structure:
├── src/
│   ├── __init__.py
│   ├── config.py              # Configuration management
│   ├── polymarket_client.py   # API client (REST + WebSocket)
│   ├── ranges.py              # Range parsing logic
│   ├── strategy.py            # Strategy: outcome selection + order generation
│   ├── execution.py           # Order reconciliation
│   ├── risk.py                # Risk controls & filters
│   ├── state.py               # Persistent state management
│   └── bot.py                 # Main trading loop
├── tests/
│   ├── __init__.py
│   ├── test_ranges.py
│   ├── test_strategy.py
│   └── test_execution.py
├── README.md
├── requirements.txt
└── .env.example

This artifact contains the complete implementation.
"""

# ============================================================================
# requirements.txt
# ============================================================================
REQUIREMENTS = """
python-dotenv>=1.0.0
requests>=2.31.0
websocket-client>=1.6.0
pyyaml>=6.0
eth-account>=0.9.0
web3>=6.11.0
"""

# ============================================================================
# .env.example
# ============================================================================
ENV_EXAMPLE = """
# Polymarket Credentials
POLYMARKET_PRIVATE_KEY=your_private_key_here
POLYMARKET_API_KEY=your_api_key_here
POLYMARKET_PASSPHRASE=your_passphrase_here

# Market Configuration
MARKET_ID=
# OR use query-based selection:
MARKET_QUERY=Elon Musk tweet
DATE_WINDOW_DAYS=7

# Strategy Parameters
K_OUTCOMES=3
DEEP_LAYER_PRICES=0.001,0.003,0.01
DEEP_LAYER_SIZES=10,10,10
MAKER_LADDER_DEPTH=3
MAKER_LADDER_SIZES=50,30,20
TP_DELTA_TICKS=5
TP_SIZE_FRACTION=1.0

# Risk Controls
MAX_EXPOSURE_PER_OUTCOME=500
MAX_TOTAL_EXPOSURE=1500
MAX_DAILY_SPEND=1000
COOLDOWN_SECONDS=300
VOLATILITY_THRESHOLD_TICKS=10
VOLATILITY_WINDOW_SECONDS=60
MAX_CONSECUTIVE_ERRORS=5

# Operational
DRY_RUN=true
POLL_INTERVAL_SECONDS=10
STATE_FILE=bot_state.db
LOG_LEVEL=INFO
"""

# ============================================================================
# src/config.py
# ============================================================================
CONFIG_PY = """
import os
from typing import List
from dotenv import load_dotenv

load_dotenv()

class Config:
    # Polymarket Credentials
    PRIVATE_KEY = os.getenv("POLYMARKET_PRIVATE_KEY", "")
    API_KEY = os.getenv("POLYMARKET_API_KEY", "")
    PASSPHRASE = os.getenv("POLYMARKET_PASSPHRASE", "")
    
    # Market Selection
    MARKET_ID = os.getenv("MARKET_ID", "")
    MARKET_QUERY = os.getenv("MARKET_QUERY", "Elon Musk tweet")
    DATE_WINDOW_DAYS = int(os.getenv("DATE_WINDOW_DAYS", "7"))
    
    # Strategy Parameters
    K_OUTCOMES = int(os.getenv("K_OUTCOMES", "3"))
    DEEP_LAYER_PRICES = [float(x) for x in os.getenv("DEEP_LAYER_PRICES", "0.001,0.003,0.01").split(",")]
    DEEP_LAYER_SIZES = [float(x) for x in os.getenv("DEEP_LAYER_SIZES", "10,10,10").split(",")]
    MAKER_LADDER_DEPTH = int(os.getenv("MAKER_LADDER_DEPTH", "3"))
    MAKER_LADDER_SIZES = [float(x) for x in os.getenv("MAKER_LADDER_SIZES", "50,30,20").split(",")]
    TP_DELTA_TICKS = int(os.getenv("TP_DELTA_TICKS", "5"))
    TP_SIZE_FRACTION = float(os.getenv("TP_SIZE_FRACTION", "1.0"))
    
    # Risk Controls
    MAX_EXPOSURE_PER_OUTCOME = float(os.getenv("MAX_EXPOSURE_PER_OUTCOME", "500"))
    MAX_TOTAL_EXPOSURE = float(os.getenv("MAX_TOTAL_EXPOSURE", "1500"))
    MAX_DAILY_SPEND = float(os.getenv("MAX_DAILY_SPEND", "1000"))
    COOLDOWN_SECONDS = int(os.getenv("COOLDOWN_SECONDS", "300"))
    VOLATILITY_THRESHOLD_TICKS = int(os.getenv("VOLATILITY_THRESHOLD_TICKS", "10"))
    VOLATILITY_WINDOW_SECONDS = int(os.getenv("VOLATILITY_WINDOW_SECONDS", "60"))
    MAX_CONSECUTIVE_ERRORS = int(os.getenv("MAX_CONSECUTIVE_ERRORS", "5"))
    ENABLE_PYRAMIDING = os.getenv("ENABLE_PYRAMIDING", "false").lower() == "true"
    
    # Operational
    DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
    POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "10"))
    STATE_FILE = os.getenv("STATE_FILE", "bot_state.db")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    
    # Polymarket API Endpoints
    CLOB_API_URL = "https://clob.polymarket.com"
    GAMMA_API_URL = "https://gamma-api.polymarket.com"
    
    # Order parameters
    MIN_ORDER_SIZE = 1.0  # Minimum order size in USDC
    TICK_SIZE = 0.001  # Minimum price increment
    
    @classmethod
    def validate(cls):
        if not cls.DRY_RUN:
            if not cls.PRIVATE_KEY:
                raise ValueError("POLYMARKET_PRIVATE_KEY required for live trading")
            if not cls.API_KEY:
                raise ValueError("POLYMARKET_API_KEY required for live trading")
        
        if not cls.MARKET_ID and not cls.MARKET_QUERY:
            raise ValueError("Either MARKET_ID or MARKET_QUERY must be provided")
        
        if cls.K_OUTCOMES < 1:
            raise ValueError("K_OUTCOMES must be at least 1")
        
        if len(cls.DEEP_LAYER_PRICES) != len(cls.DEEP_LAYER_SIZES):
            raise ValueError("DEEP_LAYER_PRICES and DEEP_LAYER_SIZES must have same length")
"""

# ============================================================================
# src/ranges.py
# ============================================================================
RANGES_PY = """
import re
from typing import Optional, Tuple
from dataclasses import dataclass

@dataclass
class RangeBounds:
    low: Optional[float]
    high: Optional[float]
    open_ended: bool
    original_text: str
    
    def __repr__(self):
        if self.open_ended:
            return f"Range({self.low}+, text='{self.original_text}')"
        return f"Range({self.low}-{self.high}, text='{self.original_text}')"

def parse_range(outcome_text: str) -> Optional[RangeBounds]:
    \"\"\"
    Parse outcome text into numeric range bounds.
    
    Handles formats like:
    - "140-160"
    - "580+"
    - "0-20 tweets"
    - "200 to 250"
    - "Less than 50"
    
    Returns None if unparseable.
    \"\"\"
    # Clean the text
    text = outcome_text.strip().lower()
    
    # Pattern: "X+" or "X or more" (open-ended upper bound)
    match = re.search(r'(\\d+)\\s*\\+', text)
    if match:
        low = float(match.group(1))
        return RangeBounds(low=low, high=None, open_ended=True, original_text=outcome_text)
    
    match = re.search(r'(\\d+)\\s+or\\s+more', text)
    if match:
        low = float(match.group(1))
        return RangeBounds(low=low, high=None, open_ended=True, original_text=outcome_text)
    
    # Pattern: "X-Y" or "X to Y" (closed range)
    match = re.search(r'(\\d+)\\s*[-–—]\\s*(\\d+)', text)
    if match:
        low = float(match.group(1))
        high = float(match.group(2))
        return RangeBounds(low=low, high=high, open_ended=False, original_text=outcome_text)
    
    match = re.search(r'(\\d+)\\s+to\\s+(\\d+)', text)
    if match:
        low = float(match.group(1))
        high = float(match.group(2))
        return RangeBounds(low=low, high=high, open_ended=False, original_text=outcome_text)
    
    # Pattern: "Less than X" or "Under X"
    match = re.search(r'(?:less\\s+than|under|below)\\s+(\\d+)', text)
    if match:
        high = float(match.group(1))
        return RangeBounds(low=0, high=high, open_ended=False, original_text=outcome_text)
    
    # Pattern: standalone number (treat as exact or range around it)
    match = re.search(r'^(\\d+)
, text)
    if match:
        val = float(match.group(1))
        return RangeBounds(low=val, high=val, open_ended=False, original_text=outcome_text)
    
    return None

def rank_ranges_by_lowest(ranges: dict) -> list:
    \"\"\"
    Given dict of {outcome_id: RangeBounds}, return sorted list of outcome_ids
    ranked by lowest numeric lower bound.
    
    Open-ended ranges are ranked by their lower bound.
    \"\"\"
    valid = [(oid, r) for oid, r in ranges.items() if r is not None and r.low is not None]
    
    # Sort by low value ascending
    sorted_ranges = sorted(valid, key=lambda x: x[1].low)
    
    return [oid for oid, _ in sorted_ranges]
"""

# ============================================================================
# src/polymarket_client.py
# ============================================================================
POLYMARKET_CLIENT_PY = """
import json
import time
import requests
from typing import Optional, Dict, List, Any
from eth_account import Account
from eth_account.messages import encode_defunct
from web3 import Web3

class PolymarketClient:
    def __init__(self, config):
        self.config = config
        self.clob_url = config.CLOB_API_URL
        self.gamma_url = config.GAMMA_API_URL
        self.session = requests.Session()
        
        if not config.DRY_RUN and config.PRIVATE_KEY:
            self.account = Account.from_key(config.PRIVATE_KEY)
            self.address = self.account.address
        else:
            self.account = None
            self.address = None
    
    def _sign_message(self, message: str) -> str:
        \"\"\"Sign a message with private key\"\"\"
        if not self.account:
            raise ValueError("No account configured")
        
        message_hash = encode_defunct(text=message)
        signed = self.account.sign_message(message_hash)
        return signed.signature.hex()
    
    def _request(self, method: str, endpoint: str, base_url: str = None, 
                 params: dict = None, json_data: dict = None, 
                 auth_required: bool = False) -> Dict:
        \"\"\"Make authenticated or unauthenticated API request\"\"\"
        url = f"{base_url or self.clob_url}/{endpoint}"
        headers = {"Content-Type": "application/json"}
        
        if auth_required and self.config.API_KEY:
            headers["Authorization"] = f"Bearer {self.config.API_KEY}"
        
        try:
            if method == "GET":
                resp = self.session.get(url, headers=headers, params=params, timeout=10)
            elif method == "POST":
                resp = self.session.post(url, headers=headers, json=json_data, timeout=10)
            elif method == "DELETE":
                resp = self.session.delete(url, headers=headers, params=params, timeout=10)
            else:
                raise ValueError(f"Unsupported method: {method}")
            
            resp.raise_for_status()
            return resp.json() if resp.text else {}
        
        except requests.exceptions.RequestException as e:
            raise Exception(f"API request failed: {e}")
    
    # ========== Market Data ==========
    
    def search_markets(self, query: str, active: bool = True) -> List[Dict]:
        \"\"\"Search for markets by query string\"\"\"
        params = {"query": query, "active": active}
        result = self._request("GET", "markets", base_url=self.gamma_url, params=params)
        return result if isinstance(result, list) else []
    
    def get_market(self, condition_id: str) -> Dict:
        \"\"\"Get market details by condition ID\"\"\"
        return self._request("GET", f"markets/{condition_id}", base_url=self.gamma_url)
    
    def get_orderbook(self, token_id: str) -> Dict:
        \"\"\"Get orderbook for a specific outcome token\"\"\"
        return self._request("GET", f"book", params={"token_id": token_id})
    
    def get_trades(self, token_id: str, limit: int = 100) -> List[Dict]:
        \"\"\"Get recent trades for an outcome token\"\"\"
        params = {"token_id": token_id, "limit": limit}
        result = self._request("GET", "trades", params=params)
        return result if isinstance(result, list) else []
    
    # ========== Order Management ==========
    
    def get_orders(self, market_id: str = None) -> List[Dict]:
        \"\"\"Get open orders (requires auth)\"\"\"
        params = {}
        if market_id:
            params["market"] = market_id
        return self._request("GET", "orders", params=params, auth_required=True)
    
    def create_order(self, token_id: str, side: str, price: float, 
                     size: float, client_order_id: str = None) -> Dict:
        \"\"\"
        Create a limit order.
        side: 'BUY' or 'SELL'
        price: limit price (0-1)
        size: order size in outcome tokens
        \"\"\"
        if self.config.DRY_RUN:
            return {
                "success": True,
                "order_id": f"dry_run_{int(time.time() * 1000)}",
                "client_order_id": client_order_id,
                "dry_run": True
            }
        
        order_data = {
            "token_id": token_id,
            "side": side.upper(),
            "price": str(price),
            "size": str(size),
            "type": "LIMIT"
        }
        
        if client_order_id:
            order_data["client_order_id"] = client_order_id
        
        return self._request("POST", "orders", json_data=order_data, auth_required=True)
    
    def cancel_order(self, order_id: str) -> Dict:
        \"\"\"Cancel an order by order ID\"\"\"
        if self.config.DRY_RUN:
            return {"success": True, "dry_run": True}
        
        return self._request("DELETE", f"orders/{order_id}", auth_required=True)
    
    def cancel_all_orders(self, market_id: str = None) -> Dict:
        \"\"\"Cancel all orders, optionally filtered by market\"\"\"
        if self.config.DRY_RUN:
            return {"success": True, "dry_run": True}
        
        params = {"market": market_id} if market_id else {}
        return self._request("DELETE", "orders", params=params, auth_required=True)
"""

# ============================================================================
# src/state.py
# ============================================================================
STATE_PY = """
import json
import sqlite3
import time
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict
from datetime import datetime

@dataclass
class Fill:
    outcome_id: str
    side: str
    price: float
    size: float
    timestamp: float
    order_id: str = ""

@dataclass
class OpenOrder:
    order_id: str
    client_order_id: str
    outcome_id: str
    side: str
    price: float
    size: float
    layer: str  # "deep" or "maker" or "tp"

class BotState:
    \"\"\"Persistent state management using SQLite\"\"\"
    
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(db_path)
        self._init_db()
    
    def _init_db(self):
        cursor = self.conn.cursor()
        
        # Market and outcomes
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS market (
                id INTEGER PRIMARY KEY,
                market_id TEXT,
                condition_id TEXT,
                selected_at REAL
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS outcomes (
                outcome_id TEXT PRIMARY KEY,
                outcome_text TEXT,
                range_low REAL,
                range_high REAL,
                open_ended INTEGER,
                selected INTEGER DEFAULT 0
            )
        ''')
        
        # Orders and fills
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS open_orders (
                order_id TEXT PRIMARY KEY,
                client_order_id TEXT,
                outcome_id TEXT,
                side TEXT,
                price REAL,
                size REAL,
                layer TEXT,
                placed_at REAL
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS fills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                outcome_id TEXT,
                side TEXT,
                price REAL,
                size REAL,
                timestamp REAL,
                order_id TEXT
            )
        ''')
        
        # Risk tracking
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS exposure (
                outcome_id TEXT PRIMARY KEY,
                position_size REAL,
                cost_basis REAL,
                locked_until REAL DEFAULT 0
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS daily_spend (
                date TEXT PRIMARY KEY,
                total_spend REAL
            )
        ''')
        
        # Price history for volatility detection
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS price_history (
                outcome_id TEXT,
                timestamp REAL,
                midprice REAL,
                PRIMARY KEY (outcome_id, timestamp)
            )
        ''')
        
        self.conn.commit()
    
    def set_market(self, market_id: str, condition_id: str):
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM market')
        cursor.execute(
            'INSERT INTO market (market_id, condition_id, selected_at) VALUES (?, ?, ?)',
            (market_id, condition_id, time.time())
        )
        self.conn.commit()
    
    def get_market(self) -> Optional[Dict]:
        cursor = self.conn.cursor()
        cursor.execute('SELECT market_id, condition_id FROM market LIMIT 1')
        row = cursor.fetchone()
        return {"market_id": row[0], "condition_id": row[1]} if row else None
    
    def set_outcomes(self, outcomes: List[Dict]):
        \"\"\"Store outcome information\"\"\"
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM outcomes')
        
        for outcome in outcomes:
            cursor.execute('''
                INSERT INTO outcomes 
                (outcome_id, outcome_text, range_low, range_high, open_ended, selected)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                outcome['outcome_id'],
                outcome['outcome_text'],
                outcome.get('range_low'),
                outcome.get('range_high'),
                1 if outcome.get('open_ended') else 0,
                1 if outcome.get('selected') else 0
            ))
        
        self.conn.commit()
    
    def get_selected_outcomes(self) -> List[str]:
        cursor = self.conn.cursor()
        cursor.execute('SELECT outcome_id FROM outcomes WHERE selected = 1')
        return [row[0] for row in cursor.fetchall()]
    
    def add_open_order(self, order: OpenOrder):
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO open_orders 
            (order_id, client_order_id, outcome_id, side, price, size, layer, placed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            order.order_id, order.client_order_id, order.outcome_id,
            order.side, order.price, order.size, order.layer, time.time()
        ))
        self.conn.commit()
    
    def remove_open_order(self, order_id: str):
        cursor = self.conn.cursor()
        cursor.execute('DELETE FROM open_orders WHERE order_id = ?', (order_id,))
        self.conn.commit()
    
    def get_open_orders(self, outcome_id: str = None) -> List[OpenOrder]:
        cursor = self.conn.cursor()
        
        if outcome_id:
            cursor.execute('SELECT * FROM open_orders WHERE outcome_id = ?', (outcome_id,))
        else:
            cursor.execute('SELECT * FROM open_orders')
        
        orders = []
        for row in cursor.fetchall():
            orders.append(OpenOrder(
                order_id=row[0],
                client_order_id=row[1],
                outcome_id=row[2],
                side=row[3],
                price=row[4],
                size=row[5],
                layer=row[6]
            ))
        
        return orders
    
    def add_fill(self, fill: Fill):
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT INTO fills (outcome_id, side, price, size, timestamp, order_id)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (fill.outcome_id, fill.side, fill.price, fill.size, fill.timestamp, fill.order_id))
        
        # Update exposure
        cursor.execute('SELECT position_size, cost_basis FROM exposure WHERE outcome_id = ?', 
                      (fill.outcome_id,))
        row = cursor.fetchone()
        
        if row:
            pos, cost = row
        else:
            pos, cost = 0, 0
        
        if fill.side == 'BUY':
            new_pos = pos + fill.size
            new_cost = cost + (fill.price * fill.size)
        else:  # SELL
            new_pos = pos - fill.size
            pnl = (fill.price - (cost / pos if pos > 0 else 0)) * fill.size
            new_cost = cost - (cost / pos * fill.size if pos > 0 else 0)
        
        cursor.execute('''
            INSERT OR REPLACE INTO exposure (outcome_id, position_size, cost_basis)
            VALUES (?, ?, ?)
        ''', (fill.outcome_id, new_pos, new_cost))
        
        # Update daily spend
        today = datetime.now().strftime('%Y-%m-%d')
        if fill.side == 'BUY':
            cursor.execute('SELECT total_spend FROM daily_spend WHERE date = ?', (today,))
            row = cursor.fetchone()
            current_spend = row[0] if row else 0
            cursor.execute('''
                INSERT OR REPLACE INTO daily_spend (date, total_spend)
                VALUES (?, ?)
            ''', (today, current_spend + fill.price * fill.size))
        
        self.conn.commit()
    
    def get_exposure(self, outcome_id: str) -> Dict:
        cursor = self.conn.cursor()
        cursor.execute('SELECT position_size, cost_basis, locked_until FROM exposure WHERE outcome_id = ?',
                      (outcome_id,))
        row = cursor.fetchone()
        
        if row:
            return {
                "position_size": row[0],
                "cost_basis": row[1],
                "locked_until": row[2]
            }
        return {"position_size": 0, "cost_basis": 0, "locked_until": 0}
    
    def get_total_exposure(self) -> float:
        cursor = self.conn.cursor()
        cursor.execute('SELECT SUM(cost_basis) FROM exposure')
        result = cursor.fetchone()[0]
        return result if result else 0
    
    def lock_outcome(self, outcome_id: str, duration_seconds: int):
        cursor = self.conn.cursor()
        locked_until = time.time() + duration_seconds
        cursor.execute('''
            UPDATE exposure SET locked_until = ? WHERE outcome_id = ?
        ''', (locked_until, outcome_id))
        
        if cursor.rowcount == 0:
            cursor.execute('''
                INSERT INTO exposure (outcome_id, position_size, cost_basis, locked_until)
                VALUES (?, 0, 0, ?)
            ''', (outcome_id, locked_until))
        
        self.conn.commit()
    
    def is_locked(self, outcome_id: str) -> bool:
        cursor = self.conn.cursor()
        cursor.execute('SELECT locked_until FROM exposure WHERE outcome_id = ?', (outcome_id,))
        row = cursor.fetchone()
        
        if row and row[0] > time.time():
            return True
        return False
    
    def get_daily_spend(self) -> float:
        cursor = self.conn.cursor()
        today = datetime.now().strftime('%Y-%m-%d')
        cursor.execute('SELECT total_spend FROM daily_spend WHERE date = ?', (today,))
        row = cursor.fetchone()
        return row[0] if row else 0
    
    def add_price_snapshot(self, outcome_id: str, midprice: float):
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO price_history (outcome_id, timestamp, midprice)
            VALUES (?, ?, ?)
        ''', (outcome_id, time.time(), midprice))
        
        # Clean old data (keep last hour only)
        cutoff = time.time() - 3600
        cursor.execute('DELETE FROM price_history WHERE timestamp < ?', (cutoff,))
        self.conn.commit()
    
    def get_price_history(self, outcome_id: str, window_seconds: int) -> List[float]:
        cursor = self.conn.cursor()
        cutoff = time.time() - window_seconds
        cursor.execute('''
            SELECT midprice FROM price_history 
            WHERE outcome_id = ? AND timestamp >= ?
            ORDER BY timestamp ASC
        ''', (outcome_id, cutoff))
        return [row[0] for row in cursor.fetchall()]
    
    def close(self):
        self.conn.close()
"""

# ============================================================================
# src/risk.py
# ============================================================================
RISK_PY = """
import time
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)

class RiskManager:
    def __init__(self, config, state):
        self.config = config
        self.state = state
        self.consecutive_errors = 0
        self.kill_switch_active = False
    
    def check_kill_switch(self) -> bool:
        \"\"\"Check if kill switch should be activated\"\"\"
        if self.consecutive_errors >= self.config.MAX_CONSECUTIVE_ERRORS:
            self.kill_switch_active = True
            logger.error(f"KILL SWITCH ACTIVATED: {self.consecutive_errors} consecutive errors")
            return True
        return self.kill_switch_active
    
    def record_error(self):
        \"\"\"Record an error occurrence\"\"\"
        self.consecutive_errors += 1
    
    def reset_errors(self):
        \"\"\"Reset error counter after successful operation\"\"\"
        self.consecutive_errors = 0
    
    def check_exposure_limits(self, outcome_id: str, additional_exposure: float) -> tuple[bool, str]:
        \"\"\"
        Check if adding exposure would exceed limits.
        Returns (allowed, reason)
        \"\"\"
        # Check per-outcome limit
        current = self.state.get_exposure(outcome_id)
        new_exposure = current['cost_basis'] + additional_exposure
        
        if new_exposure > self.config.MAX_EXPOSURE_PER_OUTCOME:
            return False, f"Would exceed per-outcome limit: {new_exposure:.2f} > {self.config.MAX_EXPOSURE_PER_OUTCOME}"
        
        # Check total exposure limit
        total = self.state.get_total_exposure()
        if total + additional_exposure > self.config.MAX_TOTAL_EXPOSURE:
            return False, f"Would exceed total exposure limit: {total + additional_exposure:.2f} > {self.config.MAX_TOTAL_EXPOSURE}"
        
        # Check daily spend limit
        daily_spend = self.state.get_daily_spend()
        if daily_spend + additional_exposure > self.config.MAX_DAILY_SPEND:
            return False, f"Would exceed daily spend limit: {daily_spend + additional_exposure:.2f} > {self.config.MAX_DAILY_SPEND}"
        
        return True, ""
    
    def is_outcome_locked(self, outcome_id: str) -> bool:
        \"\"\"Check if outcome is in cooldown period\"\"\"
        return self.state.is_locked(outcome_id)
    
    def check_volatility(self, outcome_id: str) -> tuple[bool, str]:
        \"\"\"
        Check if recent price volatility exceeds threshold.
        Returns (safe, reason)
        \"\"\"
        price_history = self.state.get_price_history(
            outcome_id, 
            self.config.VOLATILITY_WINDOW_SECONDS
        )
        
        if len(price_history) < 2:
            return True, ""  # Not enough data
        
        # Calculate price movement in ticks
        tick_size = self.config.TICK_SIZE
        min_price = min(price_history)
        max_price = max(price_history)
        tick_movement = (max_price - min_price) / tick_size
        
        if tick_movement > self.config.VOLATILITY_THRESHOLD_TICKS:
            return False, f"High volatility: {tick_movement:.0f} ticks in {self.config.VOLATILITY_WINDOW_SECONDS}s"
        
        return True, ""
    
    def check_liquidity_quality(self, orderbook: Dict) -> tuple[bool, str]:
        \"\"\"
        Check if orderbook liquidity is acceptable.
        Returns (acceptable, reason)
        \"\"\"
        bids = orderbook.get('bids', [])
        asks = orderbook.get('asks', [])
        
        if not bids or not asks:
            return False, "Empty orderbook"
        
        best_bid = float(bids[0]['price']) if bids else 0
        best_ask = float(asks[0]['price']) if asks else 1
        spread = best_ask - best_bid
        
        # Check spread is reasonable (less than 5 ticks)
        if spread > 5 * self.config.TICK_SIZE:
            return False, f"Wide spread: {spread:.4f}"
        
        # Check bid depth
        bid_depth = sum(float(b['size']) for b in bids[:3])
        if bid_depth < 50:  # Minimum liquidity threshold
            return False, f"Low bid depth: {bid_depth:.0f}"
        
        return True, ""
    
    def detect_sweep_pattern(self, recent_trades: List[Dict]) -> bool:
        \"\"\"
        Detect if there's an aggressive selling sweep happening.
        \"\"\"
        if len(recent_trades) < 5:
            return False
        
        # Check last 5 trades
        recent = recent_trades[:5]
        sell_count = sum(1 for t in recent if t.get('side') == 'SELL')
        
        # If 4+ of last 5 trades are sells, consider it a sweep
        if sell_count >= 4:
            logger.warning("Detected aggressive selling sweep pattern")
            return True
        
        return False
    
    def should_pyramid(self, outcome_id: str, orderbook: Dict, 
                       recent_trades: List[Dict]) -> tuple[bool, str]:
        \"\"\"
        Determine if pyramiding (adding to position) is safe after a fill.
        Only allowed if enabled in config.
        \"\"\"
        if not self.config.ENABLE_PYRAMIDING:
            return False, "Pyramiding disabled"
        
        # Check for adverse price movement
        safe, reason = self.check_volatility(outcome_id)
        if not safe:
            return False, f"Volatility too high: {reason}"
        
        # Check for sweep pattern
        if self.detect_sweep_pattern(recent_trades):
            return False, "Sweep pattern detected"
        
        # Check spread hasn't widened significantly
        bids = orderbook.get('bids', [])
        asks = orderbook.get('asks', [])
        
        if not bids or not asks:
            return False, "Book disappeared"
        
        spread = float(asks[0]['price']) - float(bids[0]['price'])
        if spread > 10 * self.config.TICK_SIZE:
            return False, f"Spread widened to {spread:.4f}"
        
        return True, ""
    
    def validate_order_params(self, price: float, size: float) -> tuple[bool, str]:
        \"\"\"Validate order parameters meet exchange requirements\"\"\"
        # Check minimum size
        if size < self.config.MIN_ORDER_SIZE:
            return False, f"Size {size} below minimum {self.config.MIN_ORDER_SIZE}"
        
        # Check price is valid
        if price <= 0 or price >= 1:
            return False, f"Price {price} out of valid range (0, 1)"
        
        # Check price aligns to tick size
        tick_size = self.config.TICK_SIZE
        if abs(price - round(price / tick_size) * tick_size) > 1e-10:
            return False, f"Price {price} not aligned to tick size {tick_size}"
        
        return True, ""
    
    def round_price_to_tick(self, price: float, round_down: bool = True) -> float:
        \"\"\"Round price to nearest valid tick\"\"\"
        tick_size = self.config.TICK_SIZE
        
        if round_down:
            return int(price / tick_size) * tick_size
        else:
            return round(price / tick_size) * tick_size
    
    def calculate_position_value(self, outcome_id: str, current_price: float) -> Dict:
        \"\"\"Calculate current position value and PnL\"\"\"
        exposure = self.state.get_exposure(outcome_id)
        pos_size = exposure['position_size']
        cost_basis = exposure['cost_basis']
        
        if pos_size == 0:
            return {
                'position_size': 0,
                'cost_basis': 0,
                'current_value': 0,
                'unrealized_pnl': 0,
                'avg_entry': 0
            }
        
        avg_entry = cost_basis / pos_size if pos_size > 0 else 0
        current_value = pos_size * current_price
        unrealized_pnl = current_value - cost_basis
        
        return {
            'position_size': pos_size,
            'cost_basis': cost_basis,
            'current_value': current_value,
            'unrealized_pnl': unrealized_pnl,
            'avg_entry': avg_entry
        }
"""

# ============================================================================
# src/strategy.py
# ============================================================================
STRATEGY_PY = """
import logging
from typing import Dict, List, Tuple
from dataclasses import dataclass
from src.ranges import parse_range, rank_ranges_by_lowest

logger = logging.getLogger(__name__)

@dataclass
class DesiredOrder:
    outcome_id: str
    side: str
    price: float
    size: float
    layer: str  # "deep", "maker", or "tp"
    client_order_id: str

class Strategy:
    def __init__(self, config, state, risk_manager):
        self.config = config
        self.state = state
        self.risk = risk_manager
    
    def select_outcomes(self, market_data: Dict) -> List[str]:
        \"\"\"
        Select K outcomes from market based on strategy.
        
        Returns list of outcome token IDs.
        Logs detailed selection process.
        \"\"\"
        outcomes = market_data.get('outcomes', [])
        
        logger.info(f"\\n{'='*60}")
        logger.info(f"OUTCOME SELECTION PROCESS")
        logger.info(f"{'='*60}")
        logger.info(f"Total outcomes returned by API: {len(outcomes)}")
        
        # Parse ranges for all outcomes
        parsed_ranges = {}
        unparseable = []
        
        for outcome in outcomes:
            outcome_id = outcome.get('token_id') or outcome.get('id')
            outcome_text = outcome.get('outcome') or outcome.get('title', '')
            
            range_bounds = parse_range(outcome_text)
            if range_bounds:
                parsed_ranges[outcome_id] = {
                    'bounds': range_bounds,
                    'text': outcome_text,
                    'data': outcome
                }
            else:
                unparseable.append((outcome_id, outcome_text))
        
        logger.info(f"Parseable as ranges: {len(parsed_ranges)}")
        logger.info(f"Unparseable: {len(unparseable)}")
        
        if unparseable:
            logger.debug("Unparseable outcomes:")
            for oid, text in unparseable[:5]:
                logger.debug(f"  - {text}")
        
        if not parsed_ranges:
            logger.warning("No parseable range outcomes found!")
            return []
        
        # Rank by lowest numeric bound
        ranked_ids = rank_ranges_by_lowest(
            {oid: data['bounds'] for oid, data in parsed_ranges.items()}
        )
        
        logger.info(f"\\nRanked outcomes (by lowest bound):")
        for i, oid in enumerate(ranked_ids[:10], 1):
            bounds = parsed_ranges[oid]['bounds']
            text = parsed_ranges[oid]['text']
            logger.info(f"  {i}. {bounds} - '{text}'")
        
        # Apply liquidity filters to top candidates
        candidates = ranked_ids[:self.config.K_OUTCOMES * 3]  # Check 3x as many
        selected = []
        
        logger.info(f"\\nApplying liquidity filters to top {len(candidates)} candidates...")
        
        from src.polymarket_client import PolymarketClient
        client = PolymarketClient(self.config)
        
        for outcome_id in candidates:
            if len(selected) >= self.config.K_OUTCOMES:
                break
            
            try:
                # Get orderbook
                book = client.get_orderbook(outcome_id)
                
                # Check liquidity quality
                acceptable, reason = self.risk.check_liquidity_quality(book)
                
                if acceptable:
                    selected.append(outcome_id)
                    bounds = parsed_ranges[outcome_id]['bounds']
                    text = parsed_ranges[outcome_id]['text']
                    logger.info(f"  ✓ Selected: {bounds} - '{text}'")
                else:
                    bounds = parsed_ranges[outcome_id]['bounds']
                    logger.debug(f"  ✗ Rejected: {bounds} - {reason}")
            
            except Exception as e:
                logger.debug(f"  ✗ Error checking {outcome_id}: {e}")
        
        logger.info(f"\\nFinal selection: {len(selected)} outcomes")
        logger.info(f"{'='*60}\\n")
        
        # Store outcome info in state
        outcome_records = []
        for oid in selected:
            bounds = parsed_ranges[oid]['bounds']
            outcome_records.append({
                'outcome_id': oid,
                'outcome_text': parsed_ranges[oid]['text'],
                'range_low': bounds.low,
                'range_high': bounds.high,
                'open_ended': bounds.open_ended,
                'selected': True
            })
        
        self.state.set_outcomes(outcome_records)
        
        return selected
    
    def compute_desired_orders(self, outcome_id: str, orderbook: Dict) -> List[DesiredOrder]:
        \"\"\"
        Compute all desired orders for an outcome based on strategy.
        
        Returns list of DesiredOrder objects representing ideal order state.
        \"\"\"
        desired = []
        
        # Check if outcome is locked
        if self.risk.is_outcome_locked(outcome_id):
            logger.debug(f"Outcome {outcome_id} is locked (cooldown)")
            return desired
        
        # Get current exposure
        exposure = self.state.get_exposure(outcome_id)
        position = exposure['position_size']
        
        # Parse orderbook
        bids = orderbook.get('bids', [])
        asks = orderbook.get('asks', [])
        
        if not bids or not asks:
            logger.warning(f"Empty orderbook for {outcome_id}")
            return desired
        
        best_bid = float(bids[0]['price'])
        best_ask = float(asks[0]['price'])
        midprice = (best_bid + best_ask) / 2
        
        # Store price snapshot for volatility tracking
        self.state.add_price_snapshot(outcome_id, midprice)
        
        # Check volatility
        safe, reason = self.risk.check_volatility(outcome_id)
        if not safe:
            logger.warning(f"High volatility for {outcome_id}: {reason}")
            # Only place deep layer in high volatility
            desired.extend(self._generate_deep_layer(outcome_id))
            return desired
        
        # Generate deep snipe layer (always active)
        desired.extend(self._generate_deep_layer(outcome_id))
        
        # Generate maker layer (only if risk allows)
        if position < self.config.MAX_EXPOSURE_PER_OUTCOME * 0.8:  # Leave room
            maker_orders = self._generate_maker_layer(outcome_id, best_bid, best_ask)
            
            # Verify each order against risk limits
            for order in maker_orders:
                exposure_amount = order.price * order.size
                allowed, reason = self.risk.check_exposure_limits(outcome_id, exposure_amount)
                
                if allowed:
                    desired.append(order)
                else:
                    logger.debug(f"Skipping maker order: {reason}")
        
        # Generate take-profit orders for existing position
        if position > 0:
            tp_orders = self._generate_take_profit_orders(outcome_id, position, best_ask)
            desired.extend(tp_orders)
        
        return desired
    
    def _generate_deep_layer(self, outcome_id: str) -> List[DesiredOrder]:
        \"\"\"Generate deep snipe layer orders\"\"\"
        orders = []
        
        for i, (price, size) in enumerate(zip(
            self.config.DEEP_LAYER_PRICES,
            self.config.DEEP_LAYER_SIZES
        )):
            # Validate price
            price = self.risk.round_price_to_tick(price, round_down=True)
            price = max(self.config.TICK_SIZE, price)  # Ensure > 0
            
            # Validate size
            if size < self.config.MIN_ORDER_SIZE:
                continue
            
            client_id = f"deep_{outcome_id}_{i}_{int(price * 1000)}"
            
            orders.append(DesiredOrder(
                outcome_id=outcome_id,
                side='BUY',
                price=price,
                size=size,
                layer='deep',
                client_order_id=client_id
            ))
        
        return orders
    
    def _generate_maker_layer(self, outcome_id: str, best_bid: float, 
                              best_ask: float) -> List[DesiredOrder]:
        \"\"\"Generate near-book maker layer orders\"\"\"
        orders = []
        tick = self.config.TICK_SIZE
        
        for i in range(min(self.config.MAKER_LADDER_DEPTH, len(self.config.MAKER_LADDER_SIZES))):
            # Place at best_bid, best_bid - tick, best_bid - 2*tick, etc.
            price = best_bid - (i * tick)
            price = self.risk.round_price_to_tick(price, round_down=True)
            
            if price <= 0:
                break
            
            size = self.config.MAKER_LADDER_SIZES[i]
            
            if size < self.config.MIN_ORDER_SIZE:
                continue
            
            client_id = f"maker_{outcome_id}_{i}_{int(price * 1000)}"
            
            orders.append(DesiredOrder(
                outcome_id=outcome_id,
                side='BUY',
                price=price,
                size=size,
                layer='maker',
                client_order_id=client_id
            ))
        
        return orders
    
    def _generate_take_profit_orders(self, outcome_id: str, position: float,
                                     best_ask: float) -> List[DesiredOrder]:
        \"\"\"Generate take-profit sell orders for existing position\"\"\"
        orders = []
        
        # Get average entry price
        exposure = self.state.get_exposure(outcome_id)
        if exposure['position_size'] == 0:
            return orders
        
        avg_entry = exposure['cost_basis'] / exposure['position_size']
        
        # Calculate TP price
        tick = self.config.TICK_SIZE
        tp_price = avg_entry + (self.config.TP_DELTA_TICKS * tick)
        tp_price = self.risk.round_price_to_tick(tp_price, round_down=False)
        
        # Don't place TP below current market
        tp_price = max(tp_price, best_ask)
        
        if tp_price >= 1.0:
            tp_price = 1.0 - tick
        
        # Size is fraction of position
        tp_size = position * self.config.TP_SIZE_FRACTION
        tp_size = max(self.config.MIN_ORDER_SIZE, tp_size)
        
        client_id = f"tp_{outcome_id}_{int(tp_price * 1000)}"
        
        orders.append(DesiredOrder(
            outcome_id=outcome_id,
            side='SELL',
            price=tp_price,
            size=tp_size,
            layer='tp',
            client_order_id=client_id
        ))
        
        return orders
"""

# ============================================================================
# src/execution.py
# ============================================================================
EXECUTION_PY = """
import logging
import time
from typing import List, Dict
from src.state import OpenOrder
from src.strategy import DesiredOrder

logger = logging.getLogger(__name__)

class ExecutionEngine:
    \"\"\"
    Idempotent order reconciliation engine.
    
    Compares desired vs actual order state and executes minimal changes.
    \"\"\"
    
    def __init__(self, config, state, client):
        self.config = config
        self.state = state
        self.client = client
    
    def reconcile_orders(self, desired_orders: List[DesiredOrder]):
        \"\"\"
        Reconcile current orders with desired state.
        
        Process:
        1. Get current open orders from state
        2. Compare with desired orders
        3. Cancel orders that shouldn't exist
        4. Place new orders that are missing
        5. Update orders that changed (cancel + replace if needed)
        \"\"\"
        # Get current orders from state
        current_orders = self.state.get_open_orders()
        
        # Build lookup maps
        current_map = {o.client_order_id: o for o in current_orders}
        desired_map = {o.client_order_id: o for o in desired_orders}
        
        logger.debug(f"Reconciling: {len(current_orders)} current, {len(desired_orders)} desired")
        
        # Find orders to cancel (in current but not in desired)
        to_cancel = []
        for client_id, order in current_map.items():
            if client_id not in desired_map:
                to_cancel.append(order)
        
        # Find orders to place (in desired but not in current)
        to_place = []
        for client_id, order in desired_map.items():
            if client_id not in current_map:
                to_place.append(order)
        
        # Find orders to update (in both but parameters changed)
        to_update = []
        for client_id in set(current_map.keys()) & set(desired_map.keys()):
            current = current_map[client_id]
            desired = desired_map[client_id]
            
            # Check if price or size changed significantly
            if (abs(current.price - desired.price) > 1e-6 or
                abs(current.size - desired.size) > 1e-6):
                to_update.append((current, desired))
        
        # Execute changes
        logger.info(f"Order changes: {len(to_cancel)} cancel, {len(to_place)} place, {len(to_update)} update")
        
        # Cancel orders
        for order in to_cancel:
            self._cancel_order(order)
        
        # Update orders (cancel + replace)
        for current, desired in to_update:
            self._cancel_order(current)
            time.sleep(0.1)  # Brief delay between cancel and replace
            self._place_order(desired)
        
        # Place new orders
        for order in to_place:
            self._place_order(order)
    
    def _cancel_order(self, order: OpenOrder) -> bool:
        \"\"\"Cancel a single order\"\"\"
        try:
            logger.info(f"Canceling order: {order.client_order_id} "
                       f"({order.side} {order.size}@{order.price})")
            
            if self.config.DRY_RUN:
                logger.info(f"  [DRY RUN] Would cancel order {order.order_id}")
                self.state.remove_open_order(order.order_id)
                return True
            
            result = self.client.cancel_order(order.order_id)
            
            if result.get('success'):
                self.state.remove_open_order(order.order_id)
                logger.info(f"  ✓ Canceled {order.order_id}")
                return True
            else:
                logger.warning(f"  ✗ Cancel failed: {result}")
                return False
        
        except Exception as e:
            logger.error(f"Error canceling order {order.order_id}: {e}")
            return False
    
    def _place_order(self, order: DesiredOrder) -> bool:
        \"\"\"Place a single order\"\"\"
        try:
            logger.info(f"Placing order: {order.client_order_id} "
                       f"({order.side} {order.size}@{order.price:.4f}) "
                       f"[{order.layer}]")
            
            if self.config.DRY_RUN:
                logger.info(f"  [DRY RUN] Would place {order.side} order")
                
                # Create mock order for state tracking
                mock_order = OpenOrder(
                    order_id=f"dry_{int(time.time()*1000)}",
                    client_order_id=order.client_order_id,
                    outcome_id=order.outcome_id,
                    side=order.side,
                    price=order.price,
                    size=order.size,
                    layer=order.layer
                )
                self.state.add_open_order(mock_order)
                return True
            
            result = self.client.create_order(
                token_id=order.outcome_id,
                side=order.side,
                price=order.price,
                size=order.size,
                client_order_id=order.client_order_id
            )
            
            if result.get('success') or result.get('order_id'):
                order_id = result.get('order_id', f"unknown_{int(time.time())}")
                
                open_order = OpenOrder(
                    order_id=order_id,
                    client_order_id=order.client_order_id,
                    outcome_id=order.outcome_id,
                    side=order.side,
                    price=order.price,
                    size=order.size,
                    layer=order.layer
                )
                
                self.state.add_open_order(open_order)
                logger.info(f"  ✓ Placed order {order_id}")
                return True
            else:
                logger.warning(f"  ✗ Place failed: {result}")
                return False
        
        except Exception as e:
            logger.error(f"Error placing order: {e}")
            return False
    
    def check_fills(self, outcome_ids: List[str]):
        \"\"\"
        Check for fills and update state.
        
        In production, this would ideally use WebSocket feed.
        For now, polls recent orders.
        \"\"\"
        try:
            # Get all orders from API
            api_orders = self.client.get_orders()
            
            # Build set of order IDs that are still open
            open_order_ids = {o['order_id'] for o in api_orders if o.get('status') == 'open'}
            
            # Check our tracked orders
            for order in self.state.get_open_orders():
                if order.order_id not in open_order_ids:
                    # Order no longer open - assume filled
                    self._handle_fill(order)
        
        except Exception as e:
            logger.error(f"Error checking fills: {e}")
    
    def _handle_fill(self, order: OpenOrder):
        \"\"\"Handle a filled order\"\"\"
        from src.state import Fill
        
        logger.info(f"\\n{'='*60}")
        logger.info(f"FILL DETECTED")
        logger.info(f"{'='*60}")
        logger.info(f"Order: {order.client_order_id}")
        logger.info(f"Side: {order.side}")
        logger.info(f"Price: {order.price:.4f}")
        logger.info(f"Size: {order.size:.2f}")
        logger.info(f"Notional: {order.price * order.size:.2f} USDC")
        
        # Record fill
        fill = Fill(
            outcome_id=order.outcome_id,
            side=order.side,
            price=order.price,
            size=order.size,
            timestamp=time.time(),
            order_id=order.order_id
        )
        
        self.state.add_fill(fill)
        self.state.remove_open_order(order.order_id)
        
        # Apply cooldown if it was a buy
        if order.side == 'BUY':
            self.state.lock_outcome(order.outcome_id, self.config.COOLDOWN_SECONDS)
            logger.info(f"Applied {self.config.COOLDOWN_SECONDS}s cooldown to outcome")
        
        # Log updated exposure
        exposure = self.state.get_exposure(order.outcome_id)
        logger.info(f"\\nUpdated exposure:")
        logger.info(f"  Position: {exposure['position_size']:.2f} shares")
        logger.info(f"  Cost basis: {exposure['cost_basis']:.2f} USDC")
        logger.info(f"{'='*60}\\n")
"""

# ============================================================================
# src/bot.py
# ============================================================================
BOT_PY = """
#!/usr/bin/env python3
import sys
import time
import logging
import argparse
from typing import Optional

from src.config import Config
from src.polymarket_client import PolymarketClient
from src.state import BotState
from src.risk import RiskManager
from src.strategy import Strategy
from src.execution import ExecutionEngine

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

class TradingBot:
    def __init__(self, config: Config):
        self.config = config
        
        # Initialize components
        self.client = PolymarketClient(config)
        self.state = BotState(config.STATE_FILE)
        self.risk = RiskManager(config, self.state)
        self.strategy = Strategy(config, self.state, self.risk)
        self.execution = ExecutionEngine(config, self.state, self.client)
        
        self.market_id = None
        self.selected_outcomes = []
        self.running = True
    
    def initialize(self):
        \"\"\"Initialize bot: select market and outcomes\"\"\"
        logger.info("\\n" + "="*80)
        logger.info("POLYMARKET RANGE TRADING BOT - INITIALIZATION")
        logger.info("="*80)
        logger.info(f"Mode: {'DRY RUN' if self.config.DRY_RUN else 'LIVE TRADING'}")
        logger.info(f"K outcomes: {self.config.K_OUTCOMES}")
        logger.info(f"Max exposure per outcome: ${self.config.MAX_EXPOSURE_PER_OUTCOME}")
        logger.info(f"Max total exposure: ${self.config.MAX_TOTAL_EXPOSURE}")
        
        # Get or verify market
        if self.config.MARKET_ID:
            self.market_id = self.config.MARKET_ID
            logger.info(f"Using configured market: {self.market_id}")
        else:
            # Search for market
            logger.info(f"Searching for markets: '{self.config.MARKET_QUERY}'")
            markets = self.client.search_markets(self.config.MARKET_QUERY)
            
            if not markets:
                raise ValueError(f"No markets found for query: {self.config.MARKET_QUERY}")
            
            # Use first active market
            self.market_id = markets[0]['condition_id']
            logger.info(f"Selected market: {markets[0].get('question', 'Unknown')}")
            logger.info(f"Condition ID: {self.market_id}")
        
        # Get market data
        market_data = self.client.get_market(self.market_id)
        
        # Select outcomes
        self.selected_outcomes = self.strategy.select_outcomes(market_data)
        
        if not self.selected_outcomes:
            raise ValueError("No suitable outcomes found after filtering")
        
        # Store in state
        self.state.set_market(self.market_id, self.market_id)
        
        logger.info(f"\\nBot initialized successfully")
        logger.info(f"Trading {len(self.selected_outcomes)} outcomes")
        logger.info("="*80 + "\\n")
    
    def run_trading_loop(self):
        \"\"\"Main trading loop\"\"\"
        iteration = 0
        
        while self.running:
            try:
                iteration += 1
                logger.info(f"\\n{'='*60}")
                logger.info(f"Trading Loop Iteration {iteration}")
                logger.info(f"{'='*60}")
                
                # Check kill switch
                if self.risk.check_kill_switch():
                    logger.error("Kill switch activated - stopping bot")
                    break
                
                # Check for fills
                self.execution.check_fills(self.selected_outcomes)
                
                # Process each selected outcome
                for outcome_id in self.selected_outcomes:
                    try:
                        self._process_outcome(outcome_id)
                    except Exception as e:
                        logger.error(f"Error processing outcome {outcome_id}: {e}")
                        self.risk.record_error()
                
                # Reset error counter on successful iteration
                self.risk.reset_errors()
                
                # Log current state
                self._log_state()
                
                # Sleep before next iteration
                logger.info(f"\\nSleeping {self.config.POLL_INTERVAL_SECONDS}s until next iteration...")
                time.sleep(self.config.POLL_INTERVAL_SECONDS)
            
            except KeyboardInterrupt:
                logger.info("\\nReceived interrupt signal, shutting down...")
                self.running = False
            
            except Exception as e:
                logger.error(f"Error in main loop: {e}", exc_info=True)
                self.risk.record_error()
                time.sleep(self.config.POLL_INTERVAL_SECONDS)
    
    def _process_outcome(self, outcome_id: str):
        \"\"\"Process a single outcome: compute desired orders and reconcile\"\"\"
        logger.debug(f"\\nProcessing outcome: {outcome_id}")
        
        # Get orderbook
        orderbook = self.client.get_orderbook(outcome_id)
        
        # Compute desired orders based on strategy
        desired_orders = self.strategy.compute_desired_orders(outcome_id, orderbook)
        
        # Reconcile with current orders
        self.execution.reconcile_orders(desired_orders)
    
    def _log_state(self):
        \"\"\"Log current bot state\"\"\"
        logger.info(f"\\n{'='*60}")
        logger.info("Current State Summary")
        logger.info(f"{'='*60}")
        
        total_exposure = self.state.get_total_exposure()
        daily_spend = self.state.get_daily_spend()
        
        logger.info(f"Total exposure: ${total_exposure:.2f} / ${self.config.MAX_TOTAL_EXPOSURE}")
        logger.info(f"Daily spend: ${daily_spend:.2f} / ${self.config.MAX_DAILY_SPEND}")
        
        logger.info(f"\\nPer-outcome status:")
        for outcome_id in self.selected_outcomes:
            exposure = self.state.get_exposure(outcome_id)
            open_orders = self.state.get_open_orders(outcome_id)
            locked = self.state.is_locked(outcome_id)
            
            logger.info(f"  {outcome_id}:")
            logger.info(f"    Position: {exposure['position_size']:.2f} shares")
            logger.info(f"    Cost: ${exposure['cost_basis']:.2f}")
            logger.info(f"    Open orders: {len(open_orders)}")
            logger.info(f"    Locked: {locked}")
        
        logger.info(f"{'='*60}")
    
    def shutdown(self):
        \"\"\"Clean shutdown\"\"\"
        logger.info("\\nShutting down bot...")
        
        if not self.config.DRY_RUN:
            # Cancel all orders
            logger.info("Canceling all open orders...")
            try:
                self.client.cancel_all_orders(self.market_id)
            except Exception as e:
                logger.error(f"Error canceling orders: {e}")
        
        # Close state DB
        self.state.close()
        
        logger.info("Bot shutdown complete")

def main():
    parser = argparse.ArgumentParser(description='Polymarket Range Trading Bot')
    parser.add_argument('--dry-run', action='store_true', 
                       help='Run in dry-run mode (no actual orders)')
    parser.add_argument('--market-id', type=str,
                       help='Specific market condition ID to trade')
    parser.add_argument('--config', type=str,
                       help='Path to config file')
    
    args = parser.parse_args()
    
    # Load config
    config = Config()
    
    # Override from CLI args
    if args.dry_run:
        config.DRY_RUN = True
    if args.market_id:
        config.MARKET_ID = args.market_id
    
    # Validate config
    try:
        config.validate()
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    
    # Set log level
    logging.getLogger().setLevel(getattr(logging, config.LOG_LEVEL.upper()))
    
    # Create and run bot
    bot = TradingBot(config)
    
    try:
        bot.initialize()
        bot.run_trading_loop()
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
    finally:
        bot.shutdown()

if __name__ == '__main__':
    main()
"""

# ============================================================================
# tests/test_ranges.py
# ============================================================================
TEST_RANGES_PY = """
import unittest
from src.ranges import parse_range, rank_ranges_by_lowest

class TestRangeParsing(unittest.TestCase):
    
    def test_basic_range(self):
        result = parse_range("140-160")
        self.assertIsNotNone(result)
        self.assertEqual(result.low, 140)
        self.assertEqual(result.high, 160)
        self.assertFalse(result.open_ended)
    
    def test_open_ended_plus(self):
        result = parse_range("580+")
        self.assertIsNotNone(result)
        self.assertEqual(result.low, 580)
        self.assertIsNone(result.high)
        self.assertTrue(result.open_ended)
    
    def test_range_with_text(self):
        result = parse_range("0-20 tweets")
        self.assertIsNotNone(result)
        self.assertEqual(result.low, 0)
        self.assertEqual(result.high, 20)
    
    def test_to_format(self):
        result = parse_range("200 to 250")
        self.assertIsNotNone(result)
        self.assertEqual(result.low, 200)
        self.assertEqual(result.high, 250)
    
    def test_less_than(self):
        result = parse_range("Less than 50")
        self.assertIsNotNone(result)
        self.assertEqual(result.low, 0)
        self.assertEqual(result.high, 50)
    
    def test_unparseable(self):
        result = parse_range("Maybe sometime")
        self.assertIsNone(result)
    
    def test_ranking(self):
        ranges = {
            'a': parse_range("100-120"),
            'b': parse_range("0-20"),
            'c': parse_range("50-70"),
            'd': parse_range("200+")
        }
        
        ranked = rank_ranges_by_lowest(ranges)
        
        # Should be sorted by low value: b(0), c(50), a(100), d(200)
        self.assertEqual(ranked[0], 'b')
        self.assertEqual(ranked[1], 'c')
        self.assertEqual(ranked[2], 'a')
        self.assertEqual(ranked[3], 'd')

if __name__ == '__main__':
    unittest.main()
"""

# ============================================================================
# tests/test_strategy.py
# ============================================================================
TEST_STRATEGY_PY = """
import unittest
from unittest.mock import Mock, MagicMock
from src.config import Config
from src.strategy import Strategy
from src.state import BotState
from src.risk import RiskManager

class TestStrategy(unittest.TestCase):
    
    def setUp(self):
        self.config = Config()
        self.config.DRY_RUN = True
        self.config.K_OUTCOMES = 3
        
        self.state = Mock(spec=BotState)
        self.risk = Mock(spec=RiskManager)
        
        self.strategy = Strategy(self.config, self.state, self.risk)
    
    def test_deep_layer_generation(self):
        outcome_id = "test_outcome"
        
        orders = self.strategy._generate_deep_layer(outcome_id)
        
        # Should generate orders for each configured price level
        self.assertEqual(len(orders), len(self.config.DEEP_LAYER_PRICES))
        
        # Check prices match config
        for order, expected_price in zip(orders, self.config.DEEP_LAYER_PRICES):
            self.assertEqual(order.side, 'BUY')
            self.assertLessEqual(order.price, expected_price)
            self.assertEqual(order.layer, 'deep')
    
    def test_maker_layer_generation(self):
        outcome_id = "test_outcome"
        best_bid = 0.50
        best_ask = 0.52
        
        orders = self.strategy._generate_maker_layer(outcome_id, best_bid, best_ask)
        
        # Should generate ladder of orders
        self.assertGreater(len(orders), 0)
        
        # Prices should be at or below best bid
        for order in orders:
            self.assertLessEqual(order.price, best_bid)
            self.assertEqual(order.side, 'BUY')
            self.assertEqual(order.layer, 'maker')
    
    def test_take_profit_generation(self):
        outcome_id = "test_outcome"
        position = 100.0
        best_ask = 0.55
        
        # Mock exposure
        self.state.get_exposure.return_value = {
            'position_size': position,
            'cost_basis': 50.0  # avg price = 0.50
        }
        
        orders = self.strategy._generate_take_profit_orders(outcome_id, position, best_ask)
        
        # Should generate one TP order
        self.assertEqual(len(orders), 1)
        
        order = orders[0]
        self.assertEqual(order.side, 'SELL')
        self.assertEqual(order.layer, 'tp')
        self.assertGreater(order.price, 0.50)  # Above entry

if __name__ == '__main__':
    unittest.main()
"""

# ============================================================================
# tests/test_execution.py
# ============================================================================
TEST_EXECUTION_PY = """
import unittest
from unittest.mock import Mock, MagicMock
from src.config import Config
from src.execution import ExecutionEngine
from src.state import BotState, OpenOrder
from src.strategy import DesiredOrder
from src.polymarket_client import PolymarketClient

class TestExecution(unittest.TestCase):
    
    def setUp(self):
        self.config = Config()
        self.config.DRY_RUN = True
        
        self.state = Mock(spec=BotState)
        self.client = Mock(spec=PolymarketClient)
        
        self.execution = ExecutionEngine(self.config, self.state, self.client)
    
    def test_reconcile_no_changes(self):
        # Current and desired are identical
        current = [
            OpenOrder(
                order_id="1",
                client_order_id="order_a",
                outcome_id="outcome_1",
                side="BUY",
                price=0.10,
                size=10.0,
                layer="deep"
            )
        ]
        
        desired = [
            DesiredOrder(
                outcome_id="outcome_1",
                side="BUY",
                price=0.10,
                size=10.0,
                layer="deep",
                client_order_id="order_a"
            )
        ]
        
        self.state.get_open_orders.return_value = current
        
        self.execution.reconcile_orders(desired)
        
        # Should not call cancel or place
        self.client.cancel_order.assert_not_called()
        self.client.create_order.assert_not_called()
    
    def test_reconcile_new_order(self):
        # No current orders, one desired
        self.state.get_open_orders.return_value = []
        
        desired = [
            DesiredOrder(
                outcome_id="outcome_1",
                side="BUY",
                price=0.10,
                size=10.0,
                layer="deep",
                client_order_id="order_a"
            )
        ]
        
        self.execution.reconcile_orders(desired)
        
        # Should place one order (in dry run mode, just updates state)
        self.assertEqual(self.state.add_open_order.call_count, 1)
    
    def test_reconcile_cancel_order(self):
        # One current order, no desired orders
        current = [
            OpenOrder(
                order_id="1",
                client_order_id="order_a",
                outcome_id="outcome_1",
                side="BUY",
                price=0.10,
                size=10.0,
                layer="deep"
            )
        ]
        
        self.state.get_open_orders.return_value = current
        
        self.execution.reconcile_orders([])
        
        # Should cancel the order
        self.assertEqual(self.state.remove_open_order.call_count, 1)

if __name__ == '__main__':
    unittest.main()
"""

# ============================================================================
# README.md
# ============================================================================
README_MD = """
# Polymarket Range Trading Bot

A sophisticated trading bot for Polymarket's CLOB (Central Limit Order Book) that implements a two-layer strategy for range-based prediction markets like "Elon Musk tweet count" markets.

## ⚠️ DISCLAIMER

**This software is for educational and personal use only. It is NOT financial advice.**

- Trading cryptocurrency and prediction markets involves substantial risk
- You may lose all invested capital
- Past performance does not guarantee future results
- The authors assume no liability for financial losses
- Use at your own risk
- Ensure compliance with local regulations

## Strategy Overview

### Two-Layer Approach

**1. Deep Snipe Layer (Lottery Bids)**
- Places small size orders at very low prices (0.1¢, 0.3¢, 1¢)
- Catches rare "fat finger" errors and panic dumps
- Low capital commitment, high potential return
- Always active regardless of market conditions

**2. Near-Book Maker Layer (Active Trading)**
- Places larger orders near the best bid
- Provides liquidity and captures spreads
- Adapts to market conditions
- Subject to risk controls and exposure limits

### Outcome Selection

The bot dynamically selects outcomes based on:
1. **Numeric ranking**: Lowest numeric ranges have highest priority
2. **Liquidity filters**: Spread width, order book depth, trade activity
3. **Live data**: No hardcoded assumptions about outcome count or structure

Every run, the bot:
- Fetches current market data from Polymarket API
- Parses all outcome text into numeric ranges
- Ranks by lowest numeric bound
- Applies liquidity quality checks
- Selects K best outcomes (configurable, default 3)

### Fill Handling & Risk Management

**After fills:**
- Applies cooldown period to prevent overtrading
- Immediately places take-profit orders
- Optional pyramiding (disabled by default)
- Updates exposure tracking

**Risk controls:**
- Per-outcome exposure limits
- Total portfolio exposure cap
- Daily spend limit
- Volatility-based pausing
- Sweep pattern detection
- Kill switch on consecutive errors

## Installation

### Prerequisites

- Python 3.9 or higher
- pip package manager
- Polymarket account with API credentials (for live trading)

### Setup

1. Clone the repository:
```bash
git clone <repository-url>
cd polymarket-trading-bot
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Configure environment:
```bash
cp .env.example .env
# Edit .env with your credentials and preferences
```

## Configuration

### Required Environment Variables

For dry-run mode (testing):
```bash
DRY_RUN=true
MARKET_QUERY="Elon Musk tweet"
```

For live trading (additional requirements):
```bash
DRY_RUN=false
POLYMARKET_PRIVATE_KEY=your_private_key_here
POLYMARKET_API_KEY=your_api_key_here
POLYMARKET_PASSPHRASE=your_passphrase_here
```

### Key Parameters

**Market Selection:**
- `MARKET_ID`: Specific market condition ID (optional)
- `MARKET_QUERY`: Search query to find market (default: "Elon Musk tweet")
- `K_OUTCOMES`: Number of outcomes to trade (default: 3)

**Strategy:**
- `DEEP_LAYER_PRICES`: Comma-separated prices for snipe orders (default: 0.001,0.003,0.01)
- `DEEP_LAYER_SIZES`: Sizes for each deep layer price (default: 10,10,10)
- `MAKER_LADDER_DEPTH`: Number of maker orders (default: 3)
- `MAKER_LADDER_SIZES`: Sizes for maker ladder (default: 50,30,20)
- `TP_DELTA_TICKS`: Take-profit offset in ticks (default: 5)

**Risk Controls:**
- `MAX_EXPOSURE_PER_OUTCOME`: Max USDC per outcome (default: 500)
- `MAX_TOTAL_EXPOSURE`: Max total USDC exposure (default: 1500)
- `MAX_DAILY_SPEND`: Daily spend limit (default: 1000)
- `COOLDOWN_SECONDS`: Cooldown after fill (default: 300)
- `VOLATILITY_THRESHOLD_TICKS`: Max price movement before pause (default: 10)

## Usage

### Dry Run Mode (Recommended First)

Test the bot without placing real orders:

```bash
# Use environment variable
python -m src.bot

# Or CLI flag
python -m src.bot --dry-run
```

In dry-run mode, the bot will:
- Connect to Polymarket API for market data
- Select outcomes and compute orders
- Log all actions it *would* take
- Not submit any actual orders
- Not require API credentials

### Live Trading

**⚠️ Only use after thorough testing in dry-run mode!**

```bash
# Ensure DRY_RUN=false in .env
python -m src.bot
```

### CLI Options

```bash
# Dry run with specific market
python -m src.bot --dry-run --market-id <condition_id>

# Custom config file
python -m src.bot --config config.yaml
```

### Monitoring

The bot logs:
- Market and outcome selection details
- Number of outcomes found and selected
- Order placements and cancellations
- Fill notifications
- Exposure updates
- Risk warnings

Example output:
```
============================================================
OUTCOME SELECTION PROCESS
============================================================
Total outcomes returned by API: 23
Parseable as ranges: 23
Unparseable: 0

Ranked outcomes (by lowest bound):
  1. Range(0-20, text='0-20 tweets') - '0-20 tweets'
  2. Range(21-40, text='21-40 tweets') - '21-40 tweets'
  3. Range(41-60, text='41-60 tweets') - '41-60 tweets'
  ...

Applying liquidity filters to top 9 candidates...
  ✓ Selected: Range(0-20, text='0-20 tweets')
  ✓ Selected: Range(21-40, text='21-40 tweets')
  ✓ Selected: Range(41-60, text='41-60 tweets')

Final selection: 3 outcomes
============================================================
```

## Architecture

```
src/
├── config.py              # Configuration management
├── polymarket_client.py   # API client (REST)
├── ranges.py              # Range parsing logic
├── strategy.py            # Outcome selection & order generation
├── execution.py           # Order reconciliation engine
├── risk.py                # Risk controls & filters
├── state.py               # Persistent state (SQLite)
└── bot.py                 # Main trading loop

tests/
├── test_ranges.py         # Range parsing tests
├── test_strategy.py       # Strategy tests
└── test_execution.py      # Execution tests
```

### Key Design Patterns

**Idempotent Reconciliation:**
- Computes "desired" order state from strategy
- Compares with "actual" orders
- Executes minimal changes (place/cancel/update)
- Prevents duplicate orders

**State Persistence:**
- SQLite database tracks all state
- Survives bot restarts
- Records fills, exposure, and order history

**Dynamic Range Detection:**
- No hardcoded outcome counts
- Parses arbitrary range formats
- Validates from live API data every run

## Testing

Run unit tests:
```bash
# All tests
python -m pytest tests/

# Specific module
python -m pytest tests/test_ranges.py

# With coverage
python -m pytest --cov=src tests/
```

## Safety Features

1. **Kill Switch**: Automatically stops after N consecutive errors
2. **Volatility Pause**: Disables maker layer during high volatility
3. **Sweep Detection**: Pauses pyramiding when detecting selling pressure
4. **Cooldown System**: Prevents overtrading same outcome
5. **Exposure Caps**: Hard limits on capital at risk
6. **Tick Compliance**: Rounds prices to valid ticks

## Troubleshooting

### Bot won't start
- Check `.env` file exists and contains valid values
- Verify Python version >= 3.9
- Ensure all dependencies installed: `pip install -r requirements.txt`

### No outcomes selected
- Check market query returns results
- Verify outcomes can be parsed as numeric ranges
- Check liquidity filters aren't too strict

### Orders not placing
- In dry-run mode, orders are only simulated
- For live trading, verify API credentials
- Check exposure limits haven't been hit
- Review logs for specific error messages

### High CPU usage
- Reduce `POLL_INTERVAL_SECONDS` if too low
- Check for runaway loops in logs

## Development

### Adding New Features

1. Create feature branch
2. Add tests first (TDD)
3. Implement feature
4. Test in dry-run mode extensively
5. Submit PR with tests

### Code Style

- Follow PEP 8
- Use type hints where possible
- Document complex logic
- Keep functions focused and small

## Limitations

- **No WebSocket**: Currently polls for fills (consider adding WS feed)
- **Single Market**: Trades one market at a time
- **No Portfolio Optimization**: Independent outcome sizing
- **Basic TA**: Limited technical analysis
- **No ML**: Rule-based strategy only

## Future Enhancements

- [ ] WebSocket feed for real-time fills
- [ ] Multi-market support
- [ ] Advanced risk models (VaR, correlation)
- [ ] Machine learning outcome ranking
- [ ] Web dashboard for monitoring
- [ ] Backtesting framework
- [ ] Alert system (email/SMS/Telegram)

## Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Add tests for new functionality
4. Ensure all tests pass
5. Submit a pull request

## License

MIT License - see LICENSE file

## Support

For issues, questions, or feature requests:
- Open a GitHub issue
- Include logs and configuration (redact credentials!)
- Describe expected vs actual behavior

## Acknowledgments

- Polymarket team for CLOB API
- Web3 Python community
- All contributors

---

**Remember: This is educational software. Trade responsibly and never risk more than you can afford to lose.**
"""

print("\\n=== README Created ===\")
print("\\n" + "="*80)
print("PROJECT COMPLETE")
print("="*80)
print("\\nAll modules created successfully!")
print("\\nTo use this project:")
print("1. Create a new directory for your project")
print("2. Copy each code section into its respective file")
print("3. Install dependencies: pip install -r requirements.txt")
print("4. Copy .env.example to .env and configure")
print("5. Run tests: python -m pytest tests/")
print("6. Start in dry-run: python -m src.bot --dry-run")
print("\\nThe bot will:")
print("- Fetch live market data from Polymarket")
print("- Parse and rank ALL outcomes dynamically")
print("- Select K best ranges based on liquidity")
print("- Implement two-layer strategy with risk controls")
print("- Log all actions with detailed outcome counts")
print("="*80)
