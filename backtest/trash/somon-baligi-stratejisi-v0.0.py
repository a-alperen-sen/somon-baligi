# Libraries
##################################################

import csv
import sys
import numpy as np
import plotly.graph_objects as go

##################################################


# Read Data from File
##################################################

btc_time = []

btc_open = []
btc_close = []

btc_low = []
btc_high = []

with open('unNaNData-trimmed.csv') as data:
    line_reader = csv.reader(data)

    for row in line_reader:
        if time_offset is None:
            time_offset = row[0]

        btc_time.append(row[0] - time_offset))

        btc_open.append(row[1])
        btc_close.append(row[4])

        btc_low.append(row[3])
        btc_high.append(row[2])

##################################################


        def test_func(reg_line_k, degree, bars, sl_k):
            high_regression_line = []
            close_regression_line = []
            low_regression_line = []

            for i in range(len(close)):
                print("calculating for: " + str(i))
                if i >= bars:
                    # Close RegLine
                    poly = np.poly1d(np.polyfit(time[i - bars:i], close[i - bars:i], degree))
                    val = poly(time[i])
                    close_regression_line.append(val)

                    # High RegLine
                    poly = np.poly1d(np.polyfit(time[i - bars:i], high[i - bars:i], degree))
                    val = poly(time[i])
                    high_regression_line.append(val * reg_line_k)

                    # Low RegLine
                    poly = np.poly1d(np.polyfit(time[i - bars:i], low[i - bars:i], degree))
                    val = poly(time[i])
                    low_regression_line.append(val * (reg_line_k ** -1))

                else:
                    close_regression_line.append(None)
                    high_regression_line.append(None)
                    low_regression_line.append(None)

                # Buy / Sell Cond
                if close_regression_line[i] != None and high_regression_line[i] != None and low_regression_line[
                    i] != None:
                    if close[i] > high_regression_line[i] and len(open_short_pos) == 0:
                        pos = {"entry_time": time[i], "order_type": "Sell", "entry_price": close[i], "pos_size": 50,
                               "sl": close[i] * (1 + sl_k), "order_status": "active"}
                        open_short_pos.append(pos)
                    if close[i] < low_regression_line[i] and len(open_long_pos) == 0:
                        pos = {"entry_time": time[i], "order_type": "Buy", "entry_price": close[i], "pos_size": 50,
                               "sl": close[i] * (1 - sl_k), "order_status": "active"}
                        open_long_pos.append(pos)

                    for p in open_long_pos:
                        if p["order_type"] == "Buy" and p["order_status"] == "active":

                            if (high[i] > close_regression_line[i]):
                                p["close_price"] = close_regression_line[i]
                                p["close_time"] = time[i]
                                p["order_status"] = "closed"
                                p["pnl"] = (close_regression_line[i] - p["entry_price"]) / p["entry_price"] * 100
                                closed_pos.append(p)
                                open_long_pos.remove(p)
                            # sl check
                            elif 1 < p["sl"]:
                                p["close_price"] = p["sl"]
                                p["close_time"] = time[i]
                                p["order_status"] = "closed"
                                p["pnl"] = -sl_k * 100
                                closed_pos.append(p)
                                open_long_pos.remove(p)

                    for p in open_short_pos:
                        if (p["order_type"] == "Sell" and p["order_status"] == "active"):
                            if (low[i] < close_regression_line[i]):
                                p["close_price"] = close_regression_line[i]
                                p["close_time"] = time[i]
                                p["order_status"] = "closed"
                                p["pnl"] = (p["entry_price"] - close_regression_line[i]) / p["entry_price"] * 100
                                closed_pos.append(p)
                                open_short_pos.remove(p)

                            # sl check
                            elif (high[i] > p["sl"]):
                                p["close_price"] = p["sl"]
                                p["close_time"] = time[i]
                                p["order_status"] = "closed"
                                p["pnl"] = -sl_k * 100
                                closed_pos.append(p)
                                open_short_pos.remove(p)

            # Graph
            fig = go.Figure(data=[go.Candlestick(x=time, open=open_, high=high, low=low, close=close)])
            fig.add_scatter(x=time, y=close_regression_line, mode='lines')
            fig.add_scatter(x=time, y=high_regression_line, mode='lines')
            fig.add_scatter(x=time, y=low_regression_line, mode='lines')

            for a in closed_pos:
                if (a["order_type"] == "Sell"):
                    fig.add_annotation(x=a["entry_time"], y=a["entry_price"], text="Sell", showarrow=False, yshift=10)
                    fig.add_annotation(x=a["close_time"], y=a["close_price"], text="Short_Close", showarrow=False,
                                       yshift=10)

                elif (a["order_type"] == "Buy"):
                    fig.add_annotation(x=a["entry_time"], y=a["entry_price"], text="Buy", showarrow=False, yshift=-10)
                    fig.add_annotation(x=a["close_time"], y=a["close_price"], text="Long_Close", showarrow=False,
                                       yshift=10)

            profit = 0
            loss = 0
            for y in closed_pos:
                if (y["pnl"] > 0):
                    profit += 1
                elif (y["pnl"] < 0):
                    loss += 1
            total = profit + loss
            if (total != 0):
                print("For reg_line_k = " + str(reg_line_k) + " Profit: " + str(profit) + "  Loss: " + str(
                    loss) + " Total: " + str(total) + " SuccesRate: " + str(profit / (total) * 100))
            else:
                print("For reg_line_k = " + str(reg_line_k) + " Profit: " + str(profit) + "  Loss: " + str(
                    loss) + " Total: " + str(total) + " SuccesRate: 0")
            fig.show()


        regression_line_k = 1.1
        stoploss_k = 0.5
        pips = 50
        dgr = 4
        test_func(regression_line_k, dgr, pips, stoploss_k)

        for x in closed_pos:
            print(x)
        """plt.scatter(time,close)
        plt.plot(time,close_regression_line)
        plt.plot(time,high_regression_line)
        plt.plot(time,low_regression_line)
        plt.show()"""
