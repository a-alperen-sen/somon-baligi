# Libraries
##################################################

import csv
import sys
import numpy
import warnings
# import matplotlib.pyplot as plot
# import plotly.graph_objects as graph

##################################################


# Quality of Life
##################################################

warnings.simplefilter('ignore', numpy.RankWarning)

##################################################


# Get Meta Data
##################################################

meta_btc_time = []
meta_btc_open = []
meta_btc_high = []
meta_btc_low = []
meta_btc_close = []

with open('BINANCE_1000PEPEUSDT.P_1.csv') as csv_file:
    meta_data = list(csv.reader(csv_file))

meta_data.pop(0)

time_offset = float(meta_data[0][0])

for row in meta_data:
    meta_btc_time.append((float(row[0]) - time_offset) / 60)
    meta_btc_open.append(float(row[1]))
    meta_btc_high.append(float(row[2]))
    meta_btc_low.append(float(row[3]))
    meta_btc_close.append(float(row[4]))


##################################################


# Trading Strategy
##################################################

def trade(t_0, t_f, number_of_candles, candle_interval, degree, offset_coefficient, stop_loss):
    balance = 1
    fee = 0.9993

    short_signal = False
    short_position = False

    long_signal = False
    long_position = False

    open_positions = []
    closed_positions = []

    '''
    meta_btc_time_regression = []
    meta_btc_high_regression = []
    meta_btc_close_regression = []
    meta_btc_low_regression = []
    '''

    high_offset_percentage = []
    low_offset_percentage = []

    short_profit = 0
    short_loss = 0
    short_positive_pnl = 0
    short_negative_pnl = 0

    long_profit = 0
    long_loss = 0
    long_positive_pnl = 0
    long_negative_pnl = 0

    t = t_0

    while t < t_f:
        # Get Data
        ##################################################
        dt = number_of_candles * candle_interval
        data = meta_data[(t - dt):t]

        btc_time = []
        btc_open = []
        btc_high = []
        btc_low = []
        btc_close = []

        high = -sys.maxsize
        low = sys.maxsize

        for time in range(dt):
            if float(data[time][2]) > high:
                high = float(data[time][2])

            if float(data[time][3]) < low:
                low = float(data[time][3])

            if (time + 1) % candle_interval == 0:
                btc_time.append((float(data[time][0]) - time_offset) / 60)
                btc_open.append(float(data[time - candle_interval + 1][1])) \
                    if time + 1 == candle_interval else btc_open.append(float(data[time - candle_interval][4]))
                btc_high.append(high)
                btc_low.append(low)
                btc_close.append(float(data[time][4]))
                high = -sys.maxsize
                low = sys.maxsize

        # line = numpy.linspace(t - dt, t)
        ##################################################

        # Regression
        ##################################################
        high_offset = offset_coefficient * (sum(btc_high) - sum(btc_close)) / len(btc_time)
        low_offset = offset_coefficient * (sum(btc_close) - sum(btc_low)) / len(btc_time)
        offset_btc_high = [x + high_offset for x in btc_high]
        offset_btc_low = [x - low_offset for x in btc_low]

        high_offset_percentage.append((high_offset / btc_close[-1]) * 100)
        low_offset_percentage.append((low_offset / btc_close[-1]) * 100)

        btc_high_regression = numpy.poly1d(numpy.polyfit(btc_time, offset_btc_high, degree))
        btc_close_regression = numpy.poly1d(numpy.polyfit(btc_time, btc_close, degree))
        btc_low_regression = numpy.poly1d(numpy.polyfit(btc_time, offset_btc_low, degree))

        '''
        fig = graph.Figure(data=[graph.Candlestick
                                 (x=btc_time, open=btc_open, high=btc_high, low=btc_low, close=btc_close)])
        fig.add_scatter(x=line, y=btc_high_regression(line), mode='lines')
        fig.add_scatter(x=line, y=btc_close_regression(line), mode='lines')
        fig.add_scatter(x=line, y=btc_low_regression(line), mode='lines')
        '''
        ##################################################

        '''
        meta_btc_time_regression.append(t - 1)
        meta_btc_high_regression.append(btc_high_regression(t - 1))
        meta_btc_close_regression.append(btc_close_regression(t - 1))
        meta_btc_low_regression.append(btc_low_regression(t - 1))
        '''

        if short_position:
            if meta_btc_high[t - 1] > open_positions[0]["stop_loss"]:
                open_positions[0]["exit_time"] = meta_btc_time[t - 1]
                open_positions[0]["exit_price"] = open_positions[0]["stop_loss"]
                open_positions[0]["PnL"] = -(stop_loss * 100)
                closed_positions.append(open_positions[0])
                short_position = False
                short_loss += 1
                short_negative_pnl += open_positions[0]["PnL"]
                balance *= (1 + open_positions[0]["PnL"] / 100) * fee
                del open_positions[0]

            elif meta_btc_low[t - 1] < btc_close_regression(t - 1):
                open_positions[0]["exit_time"] = meta_btc_time[t - 1]
                open_positions[0]["exit_price"] = btc_close_regression(t - 1)
                open_positions[0]["PnL"] = ((open_positions[0]["entry_price"] / open_positions[0][
                    "exit_price"]) - 1) * 100
                closed_positions.append(open_positions[0])
                short_position = False
                if open_positions[0]["PnL"] >= 0:
                    short_profit += 1
                    short_positive_pnl += open_positions[0]["PnL"]
                    balance *= (1 + open_positions[0]["PnL"] / 100) * fee
                else:
                    short_loss += 1
                    short_negative_pnl += open_positions[0]["PnL"]
                    balance *= (1 + open_positions[0]["PnL"] / 100) * fee
                del open_positions[0]

        elif long_position:
            if meta_btc_low[t - 1] < open_positions[0]["stop_loss"]:
                open_positions[0]["exit_time"] = meta_btc_time[t - 1]
                open_positions[0]["exit_price"] = open_positions[0]["stop_loss"]
                open_positions[0]["PnL"] = -(stop_loss * 100)
                closed_positions.append(open_positions[0])
                long_position = False
                long_loss += 1
                long_negative_pnl += open_positions[0]["PnL"]
                balance *= (1 + open_positions[0]["PnL"] / 100) * fee
                del open_positions[0]

            elif meta_btc_high[t - 1] > btc_close_regression(t - 1):
                open_positions[0]["exit_time"] = meta_btc_time[t - 1]
                open_positions[0]["exit_price"] = btc_close_regression(t - 1)
                open_positions[0]["PnL"] = ((open_positions[0]["exit_price"] / open_positions[0][
                    "entry_price"]) - 1) * 100
                closed_positions.append(open_positions[0])
                long_position = False
                if open_positions[0]["PnL"] >= 0:
                    long_profit += 1
                    long_positive_pnl += open_positions[0]["PnL"]
                    balance *= (1 + open_positions[0]["PnL"] / 100) * fee
                else:
                    long_loss += 1
                    long_negative_pnl += open_positions[0]["PnL"]
                    balance *= (1 + open_positions[0]["PnL"] / 100) * fee
                del open_positions[0]

        else:
            if short_signal:
                if meta_btc_low[t - 1] < btc_high_regression(t - 1):
                    position = {"order_type": "Short", "entry_time": meta_btc_time[t - 1], "exit_time": "N/A",
                                "entry_price": btc_high_regression(t - 1), "exit_price": "N/A",
                                "stop_loss": btc_high_regression(t - 1) * (1 + stop_loss), "PnL": "N/A"}
                    open_positions.append(position)
                    short_position = True
                    short_signal = False
                    long_signal = False
                    # fig.show()
            else:
                if meta_btc_close[t - 1] > btc_high_regression(t - 1):
                    if meta_btc_high[t] < btc_high_regression(t):
                        position = {"order_type": "Short", "entry_time": meta_btc_time[t - 1], "exit_time": "N/A",
                                    "entry_price": btc_high_regression(t - 1), "exit_price": "N/A",
                                    "stop_loss": btc_high_regression(t - 1) * (1 + stop_loss), "PnL": "N/A"}
                        open_positions.append(position)
                        short_position = True
                        short_signal = False
                        long_signal = False
                        # fig.show()
                    else:
                        short_signal = True
                        long_signal = False

            if long_signal:
                if meta_btc_high[t - 1] > btc_low_regression(t - 1):
                    position = {"order_type": "Long", "entry_time": meta_btc_time[t - 1], "exit_time": "N/A",
                                "entry_price": btc_low_regression(t - 1), "exit_price": "N/A",
                                "stop_loss": btc_low_regression(t - 1) * (1 - stop_loss), "PnL": "N/A"}
                    open_positions.append(position)
                    long_position = True
                    short_signal = False
                    long_signal = False
                    # fig.show()

            else:
                if meta_btc_close[t - 1] < btc_low_regression(t - 1):
                    if meta_btc_low[t] > btc_low_regression(t):
                        position = {"order_type": "Long", "entry_time": meta_btc_time[t - 1], "exit_time": "N/A",
                                    "entry_price": btc_low_regression(t - 1), "exit_price": "N/A",
                                    "stop_loss": btc_low_regression(t - 1) * (1 - stop_loss), "PnL": "N/A"}
                        open_positions.append(position)
                        long_position = True
                        short_signal = False
                        long_signal = False
                        # fig.show()
                    else:
                        short_signal = False
                        long_signal = True

        print(t)
        t += 1

    # '''
    short_total = short_profit + short_loss
    if short_total != 0:
        short_success_rate = short_profit / short_total
    else:
        short_success_rate = "N/A"
    if short_profit != 0:
        average_short_positive_pnl = short_positive_pnl / short_profit
    else:
        average_short_positive_pnl = "N/A"
    if short_loss != 0:
        average_short_negative_pnl = short_negative_pnl / short_loss
    else:
        average_short_negative_pnl = "N/A"
    short_pnl = short_positive_pnl + short_negative_pnl

    long_total = long_profit + long_loss
    if long_total != 0:
        long_success_rate = long_profit / long_total
    else:
        long_success_rate = "N/A"
    if long_profit != 0:
        average_long_positive_pnl = long_positive_pnl / long_profit
    else:
        average_long_positive_pnl = "N/A"
    if long_loss != 0:
        average_long_negative_pnl = long_negative_pnl / long_loss
    else:
        average_long_negative_pnl = "N/A"
    long_pnl = long_positive_pnl + long_negative_pnl

    profit = short_profit + long_profit
    loss = short_loss + long_loss
    total = short_total + long_total
    if total != 0:
        success_rate = profit / total
    else:
        success_rate = "N/A"
    positive_pnl = long_positive_pnl + short_positive_pnl
    negative_pnl = long_negative_pnl + short_negative_pnl
    if profit != 0:
        average_positive_pnl = positive_pnl / profit
    else:
        average_positive_pnl = "N/A"
    if loss != 0:
        average_negative_pnl = negative_pnl / loss
    else:
        average_negative_pnl = "N/A"
    pnl = short_pnl + long_pnl

    average_high_offset_percentage = sum(high_offset_percentage) / len(high_offset_percentage)
    average_low_offset_percentage = sum(low_offset_percentage) / len(low_offset_percentage)
    if len(closed_positions) != 0:
        average_position_duration = 0

        for p in closed_positions:
            average_position_duration += p['exit_time'] - p['entry_time']

        average_position_duration /= len(closed_positions)

    else:
        average_position_duration = "N/A"

    print("Average High Offset Percentage: " + str(average_high_offset_percentage))
    print("Average Low Offset Percentage: " + str(average_low_offset_percentage))
    print("Average Position Duration: " + str(average_position_duration))

    print("-----")

    print("Short Profit: " + str(short_profit))
    print("Short Loss: " + str(short_loss))
    print("Short Total: " + str(short_total))
    print("Short Success Rate: " + str(short_success_rate))
    print("Short Positive PnL: " + str(short_positive_pnl))
    print("Short Negative PnL: " + str(short_negative_pnl))
    print("Average Short Positive PnL: " + str(average_short_positive_pnl))
    print("Average Short Negative PnL: " + str(average_short_negative_pnl))
    print("Short PnL: " + str(short_pnl))

    print("-----")

    print("Long Profit: " + str(long_profit))
    print("Long Loss: " + str(long_loss))
    print("Long Total: " + str(long_total))
    print("Long Success Rate: " + str(long_success_rate))
    print("Long Positive PnL: " + str(long_positive_pnl))
    print("Long Negative PnL: " + str(long_negative_pnl))
    print("Average Positive PnL: " + str(average_long_positive_pnl))
    print("Average Negative PnL: " + str(average_long_negative_pnl))
    print("Long PnL: " + str(long_pnl))

    print("-----")

    print("Profit: " + str(profit))
    print("Loss: " + str(loss))
    print("Total: " + str(total))
    print("Success Rate: " + str(success_rate))
    print("Positive PnL: " + str(positive_pnl))
    print("Negative PnL: " + str(negative_pnl))
    print("Average Positive PnL: " + str(average_positive_pnl))
    print("Average Negative PnL: " + str(average_negative_pnl))
    print("PnL: " + str(pnl))

    print("-----")

    print("Balance Multiplied by " + str(balance))
    # '''

    '''
    figure = graph.Figure(data=[graph.Candlestick(x=meta_btc_time[t_0:t_f],
                                                  open=meta_btc_open[t_0:t_f], high=meta_btc_high[t_0:t_f],
                                                  low=meta_btc_low[t_0:t_f], close=meta_btc_close[t_0:t_f])])
    figure.add_scatter(x=meta_btc_time_regression, y=meta_btc_high_regression, mode='lines')
    figure.add_scatter(x=meta_btc_time_regression, y=meta_btc_close_regression, mode='lines')
    figure.add_scatter(x=meta_btc_time_regression, y=meta_btc_low_regression, mode='lines')

    for p in closed_positions:
        if p["order_type"] == "Short":
            figure.add_annotation(x=p["entry_time"], y=p["entry_price"], text="Short", showarrow=False, yshift=10)
            figure.add_annotation(x=p["exit_time"], y=p["exit_price"], text="Short_Close", showarrow=False, yshift=10)

        if p["order_type"] == "Long":
            figure.add_annotation(x=p["entry_time"], y=p["entry_price"], text="Long", showarrow=False, yshift=-10)
            figure.add_annotation(x=p["exit_time"], y=p["exit_price"], text="Long_Close", showarrow=False, yshift=10)

    figure.show()
    '''

    # return balance


##################################################


# Playground
##################################################

trade(180, 20180, 180, 1, 2, 16, 0.1)

'''
x = []
balances = []

for k in range(60, 660, 60):
    print(k)
    x.append(k)
    balances.append(trade(180, meta_btc_time[-1], 180, 1, 6, 16, 0.1))

plot.plot(x, balances)
plot.show()
'''

'''
outputs = []

for i in range(60, 540, 120):
    for j in range(1, 5, 1):
        for k in range(6, 20, 2):
            print(str(i) + ', ' + str(j) + ', ' + str(k))
            output_balance = trade(720, meta_btc_time[-1], i, 1, j, k, 0.1)
            output = {'number_of_candles': i, 'degree': j, 'offset_coefficient': k, 'balance': output_balance}
            outputs.append(output)

for o in outputs:
    print(o)
'''

##################################################
