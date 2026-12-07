# paper_trader.py
import ccxt
import pandas as pd
import time
import json
import os
from datetime import datetime

# --- CONFIGURATION ---
SYMBOL = 'BTC/USDT'
TIMEFRAME = '15m'
INITIAL_CASH = 1000.0
FEE_RATE = 0.001       # 0.1% exchange fee
STATE_FILE = 'portfolio_state.json'
TRADES_FILE = 'trade_history.csv'

# Initialize Exchange
exchange = ccxt.binance({'enableRateLimit': True})

def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, 'r') as f:
            state = json.load(f)
            # Ensure new risk-management keys exist
            if 'entry_price' not in state: state['entry_price'] = 0.0
            if 'stop_loss' not in state: state['stop_loss'] = 0.0
            return state
    return {"cash": INITIAL_CASH, "asset": 0.0, "last_action": None, "total_trades": 0, "entry_price": 0.0, "stop_loss": 0.0}

def save_state(state):
    with open(STATE_FILE, 'w') as f:
        json.dump(state, f, indent=4)

def log_trade(action, price, amount, timestamp, stop_loss=0.0):
    df = pd.DataFrame([{
        'timestamp': timestamp, 'action': action, 
        'price': price, 'amount': amount, 'stop_loss': stop_loss
    }])
    df.to_csv(TRADES_FILE, mode='a', header=not os.path.exists(TRADES_FILE), index=False)

def get_signals():
    # Fetch last 100 candles (enough for 50 EMA and 20 STD)
    bars = exchange.fetch_ohlcv(SYMBOL, timeframe=TIMEFRAME, limit=100)
    df = pd.DataFrame(bars, columns=['time', 'open', 'high', 'low', 'close', 'volume'])
    
    # 1. Trend Filter (Murphy/Pardo) - 50 EMA
    df['EMA_50'] = df['close'].ewm(span=50, adjust=False).mean()
    
    # 2. Mean Reversion / Z-Score (Chan/Murphy) - 20 SMA & StdDev
    df['SMA_20'] = df['close'].rolling(window=20).mean()
    df['STD_20'] = df['close'].rolling(window=20).std()
    df['Z_SCORE'] = (df['close'] - df['SMA_20']) / df['STD_20']
    
    curr = df.iloc[-1]
    
    return {
        'price': curr['close'],
        'ema_50': curr['EMA_50'],
        'z_score': curr['Z_SCORE'],
        'std_20': curr['STD_20'],
        'uptrend': curr['close'] > curr['EMA_50'],
        'oversold': curr['Z_SCORE'] < -1.5,
        'reverted': curr['Z_SCORE'] > 0.0
    }

def run_bot():
    print(f"Starting Quantitative Mean-Reversion Bot for {SYMBOL}...")
    state = load_state()
    
    while True:
        try:
            signals = get_signals()
            current_price = signals['price']
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            trend_status = 'UP' if signals['uptrend'] else 'DOWN'
            print(f"[{timestamp}] Price: ${current_price:.2f} | Z-Score: {signals['z_score']:.2f} | Trend: {trend_status}")

            # --- EXECUTION LOGIC ---
            if state['asset'] == 0:
                # BUY LOGIC: Uptrend + Statistically Oversold
                if signals['uptrend'] and signals['oversold']:
                    spend_amount = state['cash'] * 0.95
                    fee = spend_amount * FEE_RATE
                    actual_spend = spend_amount - fee
                    asset_bought = actual_spend / current_price
                    
                    # Dynamic Stop Loss (Chan/Douglas): 2x Standard Deviation
                    stop_loss_price = current_price - (2.0 * signals['std_20'])
                    
                    state['cash'] -= spend_amount
                    state['asset'] += asset_bought
                    state['entry_price'] = current_price
                    state['stop_loss'] = stop_loss_price
                    state['last_action'] = 'BUY'
                    state['total_trades'] += 1
                    
                    log_trade('BUY', current_price, asset_bought, timestamp, stop_loss_price)
                    print(f"   >>> EXECUTED BUY: {asset_bought:.6f} BTC @ ${current_price:.2f} | Stop Loss: ${stop_loss_price:.2f}")

            else:
                # SELL LOGIC: Reverted to Mean OR Trend Broken OR Stop Loss Hit
                hit_stop = current_price <= state['stop_loss']
                trend_broken = not signals['uptrend']
                
                if signals['reverted'] or hit_stop or trend_broken:
                    amount_sold = state['asset']
                    sell_value = amount_sold * current_price
                    fee = sell_value * FEE_RATE
                    net_value = sell_value - fee
                    
                    # Determine exit reason for logging
                    if signals['reverted']:
                        exit_reason = "Mean Reversion"
                    elif hit_stop:
                        exit_reason = "Stop Loss"
                    else:
                        exit_reason = "Trend Broken"
                    
                    state['cash'] += net_value
                    state['asset'] = 0.0
                    state['entry_price'] = 0.0
                    state['stop_loss'] = 0.0
                    state['last_action'] = f'SELL ({exit_reason})'
                    state['total_trades'] += 1
                    
                    log_trade('SELL', current_price, amount_sold, timestamp)
                    print(f"   >>> EXECUTED SELL: {amount_sold:.6f} BTC @ ${current_price:.2f} | Reason: {exit_reason}")

            save_state(state)
            time.sleep(60)

        except Exception as e:
            print(f"Error occurred: {e}. Retrying in 60 seconds...")
            time.sleep(60)

if __name__ == "__main__":
    run_bot()