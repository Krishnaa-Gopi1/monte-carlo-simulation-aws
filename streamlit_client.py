# streamlit_client.py
import streamlit as st
import yfinance as yf
import requests
from datetime import datetime, timezone
import pandas as pd
import json

# ---- CONFIG ----
LAMBDA_URL = "https://c09hdn4fie.execute-api.us-east-1.amazonaws.com/default/montecarlosim"  # <-- set this
DEFAULT_TICKER = "AAPL"

st.set_page_config(page_title="Monte Carlo (Streamlit client)", layout="centered")

st.title("Monte Carlo (Streamlit client)")

ticker = st.text_input("Ticker symbol", value=DEFAULT_TICKER).strip().upper()
period = st.selectbox("History period to download", ["1y", "2y", "5y", "10y"], index=2)
num_simulations = st.number_input("Number of simulations", min_value=1, value=1000, step=100)
days = st.number_input("Days to simulate (trading days)", min_value=1, value=252, step=1)

if st.button("Run Monte Carlo (via Lambda)"):
    if not ticker:
        st.error("Please enter a ticker.")
    else:
        try:
            st.info(f"Downloading {period} of data for {ticker}...")
            # Use auto_adjust=True to silence the FutureWarning
            raw = yf.download(ticker, period=period, progress=False, auto_adjust=True)
            if raw is None or raw.empty:
                st.error("No data returned from yfinance for that ticker / period.")
            else:
                # Extract 'Close' column reliably
                if isinstance(raw, pd.DataFrame):
                    if "Close" in raw.columns:
                        close = raw["Close"]
                    else:
                        # if DataFrame with single column named ticker (rare), try first column
                        close = raw.iloc[:, 0]
                else:
                    # fallback - try to convert whatever was returned
                    close = pd.Series(raw)

                n = len(close)
                st.success(f"Got {n} close prices. Preparing payload...")

                # Robust conversion helper for weird element types (list/ndarray/scalars)
                def to_float_safe(x):
                    # Cases: scalar, numpy scalar, list/tuple/ndarray -> try to extract numeric
                    try:
                        return float(x)
                    except Exception:
                        # If it's a sequence, try its first element
                        try:
                            return float(x[0])
                        except Exception as e:
                            raise TypeError(f"Can't convert element to float: {repr(x)}") from e

                # convert to 1D python list of floats
                try:
                    arr = close.to_numpy().ravel().tolist()
                    prices_list = [to_float_safe(x) for x in arr]
                except Exception as e:
                    st.error(f"Failed to convert prices to floats: {e}")
                    st.stop()

                if len(prices_list) < 2:
                    st.error("Not enough price points to compute returns (need >= 2).")
                    st.stop()

                payload = {
                    "ticker": ticker,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "prices": prices_list,
                    "num_simulations": int(num_simulations),
                    "days": int(days),
                }

                st.info("Sending payload to Lambda...")
                try:
                    response = requests.post(LAMBDA_URL, json=payload)

                    if response.status_code == 200:
                        result = response.json()

                        st.success("Monte Carlo simulation completed successfully.")
                        st.write("")

                        st.write(f"Simulation Results for {result['ticker']}")
                        st.write(f"Current Price: ${result['current_price']}")
                        st.write(f"Data Pulled On: {result['timestamp']}")
                        st.write("-------------------------------------------")
                        st.write(f"Expected Annual Return: {result['expected_annual_return']:.2f}")
                        st.write(f"Annual Volatility: {result['annual_volatility']:.2f}")
                        st.write("-------------------------------------------")
                        st.write(f"Mean Final Price: ${result['mean_final']:.2f}")
                        st.write(f"Median Final Price: ${result['median_final']:.2f}")
                        st.write(f"5% Worst-Case (VaR): ${result['var_5']:.2f}")
                        st.write(f"95% Best-Case: ${result['var_95']:.2f}")
                        st.write("===========================================")

                        # Optional: raw JSON for debugging
                        with st.expander("View JSON output"):
                            st.json(result)

                    else:
                        st.error(f"Lambda returned status {response.status_code}: {response.text}")

                except Exception as e:
                    st.error(f"Failed to connect to Lambda: {e}")
                    st.stop()

                
        except Exception as outer_e:
            st.exception(outer_e)

