# Portfolio Tracker

A Python command-line tool for tracking a stock portfolio. Enter tickers, buy prices and share counts, and it works out your total invested capital, current market value and percentage gain or loss for each holding. Every run is logged to `portfolio_summary.csv`.

## Features

- Holdings stored in a dictionary; repeat buys of the same ticker merge at average cost
- Tickers checked against the S&P 500 company list (`sp500_companies.csv`), showing company name and sector
- Current prices from a sample CSV, or live from Yahoo Finance with `--live`
- Per-holding and whole-portfolio gain/loss
- Timestamped log appended to `portfolio_summary.csv` with Python's built-in `csv` module

## Usage

```bash
# Type in your holdings
python portfolio.py

# Load holdings from a CSV (columns: Ticker,Shares,BuyPrice)
python portfolio.py --positions sample_positions.csv

# Use live prices (needs: pip install yfinance)
python portfolio.py --live
```

Other options: `--prices`, `--constituents`, `--output`. Run `python portfolio.py -h` for details.

## Example output

```
Ticker     Shares        Buy    Current      Invested         Value     Gain/Loss        %
------------------------------------------------------------------------------------------
AAPL        15.00     190.00     245.30      2,850.00      3,679.50       +829.50  +29.11%
MSFT         5.00     420.00     468.10      2,100.00      2,340.50       +240.50  +11.45%
NVDA        20.00     120.00     182.75      2,400.00      3,655.00     +1,255.00  +52.29%
KO          30.00      72.50      69.15      2,175.00      2,074.50       -100.50   -4.62%
INTC        50.00      35.00      24.10      1,750.00      1,205.00       -545.00  -31.14%
------------------------------------------------------------------------------------------
TOTAL                                       11,275.00     12,954.50     +1,679.50  +14.90%
```

> Prices in `sample_prices.csv` are placeholder values for testing, not real market data.

## Requirements

Python 3. `yfinance` is optional (only for `--live`).
