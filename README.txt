MOBILE ARBITRAGE DASHBOARD — V1

This is a Streamlit web app intended to be opened in Android Chrome and added to Home Screen.

Files:
- app.py
- requirements.txt

Run/host:
1. Upload these files to a GitHub repository.
2. Open https://share.streamlit.io and deploy the repository, selecting app.py.
3. Open the deployed URL in Android Chrome.
4. Chrome menu (three dots) > Add to Home screen.

Requirements:
streamlit
streamlit-autorefresh
requests
pandas

Safety:
- Public market-data only; no API keys.
- No order placement.
- No withdrawals or wallet access.
- The current net spread is indicative only. Contract multipliers, premium units,
  settlement, fees, margin, taxes, FX and order-book depth need verification.
- Do not treat positive spread as guaranteed arbitrage.
