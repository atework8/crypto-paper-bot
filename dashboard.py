# dashboard.py
import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import json
import os
import ccxt

st.set_page_config(page_title="Crypto Paper Bot Dashboard", layout="wide")
# Auto-refresh the dashboard every 15 seconds (Modern Method)
st.markdown('<meta http-equiv="refresh" content="15">', unsafe_allow_html=True)

st.title("📈 Spot Trading Paper Bot Dashboard")

# --- LOAD DATA ---
state_file = 'portfolio_state.json'
trades_file = 'trade_history.csv'

if not os.path.exists(state_file):
    st.warning("Bot is not running yet or hasn't saved state. Please start `paper_trader.py` in your terminal.")
    st.stop()

with open(state_file, 'r') as f:
    state = json.load(f)

# Fetch current price for accurate dashboard valuation
try:
    exchange = ccxt.binance({'enableRateLimit': True})
    current_price = exchange.fetch_ticker('BTC/USDT')['last']
except Exception as e:
    st.error(f"Could not fetch live price from Binance: {e}")
    current_price = 0

cash = state['cash']
asset = state['asset']
asset_value = asset * current_price
total_value = cash + asset_value
pnl = total_value - 1000.0 # Initial cash was 1000
pnl_percent = (pnl / 1000.0) * 100

# --- METRICS ---
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Portfolio Value", f"${total_value:,.2f}", f"{pnl_percent:.2f}%")
col2.metric("Available Cash (USDT)", f"${cash:,.2f}")
col3.metric("Held Asset (BTC)", f"{asset:.6f}")
col4.metric("Total Trades Executed", state.get('total_trades', 0))

st.markdown("---")

# --- TRADE HISTORY ---
st.subheader("Trade History")
if os.path.exists(trades_file):
    df_trades = pd.read_csv(trades_file)
    if not df_trades.empty:
        st.dataframe(df_trades, use_container_width=True, hide_index=True)
        
        # --- VISUAL CHART ---
        st.subheader("Trade Visualizer")
        fig = go.Figure()
        
        buys = df_trades[df_trades['action'] == 'BUY']
        sells = df_trades[df_trades['action'] == 'SELL']
        
        if not buys.empty:
            fig.add_trace(go.Scatter(
                x=buys['timestamp'], y=buys['price'], 
                mode='markers', name='Buy', 
                marker=dict(color='green', size=12, symbol='triangle-up')
            ))
        if not sells.empty:
            fig.add_trace(go.Scatter(
                x=sells['timestamp'], y=sells['price'], 
                mode='markers', name='Sell', 
                marker=dict(color='red', size=12, symbol='triangle-down')
            ))
        
        fig.update_layout(
            title="Buy/Sell Execution Points",
            xaxis_title="Time",
            yaxis_title="Price (USDT)",
            template="plotly_dark",
            height=400
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No trades executed yet. Waiting for signals...")
else:
    st.info("No trades executed yet. Waiting for signals...")

# --- BOT STATUS ---
st.markdown("---")
st.subheader("Bot Status")
last_action = state.get('last_action')
if last_action:
    st.success(f"Last Action: **{last_action}**")
else:
    st.info("Bot is running and scanning for signals. No actions taken yet.")