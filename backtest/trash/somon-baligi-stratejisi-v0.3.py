# Libraries
##################################################

import csv
import sys
import numpy
import plotly.graph_objects as graph

##################################################


# Get Meta Data
##################################################

meta_btc_time = []
meta_btc_open = []
meta_btc_high = []
meta_btc_low = []
meta_btc_close = []

with open('btc_data.csv') as csv_file:
    meta_data = list(csv.reader(csv_file))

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

        '''
        line = numpy.linspace(t - dt, t)
        '''
        ##################################################

        # Regression
        ##################################################
        high_offset = offset_coefficient * (sum(btc_high) - sum(btc_close)) / len(btc_time)
        low_offset = offset_coefficient * (sum(btc_close) - sum(btc_low)) / len(btc_time)
        offset_btc_high = [x + high_offset for x in btc_high]
        offset_btc_low = [x - low_offset for x in btc_low]

        btc_high_regression = numpy.poly1d(numpy.polyfit(btc_time, offset_btc_high, degree))
        btc_close_regression = numpy.poly1d(numpy.polyfit(btc_time, btc_close, degree))
        btc_low_regression = numpy.poly1d(numpy.polyfit(btc_time, offset_btc_low, degree))

        '''
        figure = graph.Figure(data=[graph.Candlestick(x=btc_time, open=btc_open, high=btc_high, low=btc_low, close=btc_close)])
        figure.add_scatter(x=line, y=btc_high_regression(line), mode='lines')
        figure.add_scatter(x=line, y=btc_close_regression(line), mode='lines')
        figure.add_scatter(x=line, y=btc_low_regression(line), mode='lines')
        figure.show()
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
                else:
                    short_loss += 1
                    short_negative_pnl += open_positions[0]["PnL"]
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
                else:
                    long_loss += 1
                    long_negative_pnl += open_positions[0]["PnL"]
                del open_positions[0]

        else:
            if short_signal and meta_btc_low[t - 1] < btc_high_regression(t - 1):
                position = {"order_type": "Short", "entry_time": meta_btc_time[t - 1], "exit_time": "N/A",
                            "entry_price": btc_high_regression(t - 1), "exit_price": "N/A",
                            "stop_loss": btc_high_regression(t - 1) * (1 + stop_loss), "PnL": "N/A"}
                open_positions.append(position)
                short_position = True
                short_signal = False

            if long_signal and meta_btc_high[t - 1] > btc_low_regression(t - 1):
                position = {"order_type": "Long", "stop_loss": btc_high_regression(t - 1) * (1 - stop_loss),
                            "entry_time": t, "exit_time": "N/A",
                            "entry_price": btc_low_regression(t - 1), "exit_price": "N/A"}
                open_positions.append(position)
                long_position = True
                long_signal = False

            if not short_signal and meta_btc_close[t - 1] > btc_high_regression(t - 1):
                short_signal = True

            if not long_signal and meta_btc_close[t - 1] < btc_low_regression(t - 1):
                long_signal = True

        print(t)
        t += 1

    short_total = short_profit + short_loss
    short_success_rate = short_profit / short_total
    short_pnl = short_positive_pnl + short_negative_pnl

    long_total = long_profit + long_loss
    long_success_rate = long_profit / long_total
    long_pnl = long_positive_pnl + long_negative_pnl

    profit = short_profit + long_profit
    loss = short_loss + long_loss
    total = short_total + long_total
    success_rate = profit / total
    positive_pnl = long_positive_pnl + short_positive_pnl
    negative_pnl = long_negative_pnl + short_negative_pnl
    pnl = short_pnl + long_pnl

    print("Short Profit: " + str(short_profit))
    print("Short Loss: " + str(short_loss))
    print("Short Total: " + str(short_total))
    print("Short Success Rate: " + str(short_success_rate))
    print("Short Positive PnL: " + str(short_positive_pnl))
    print("Short Negative PnL: " + str(short_negative_pnl))
    print("Short PnL: " + str(short_pnl))

    print("-----")

    print("Long Profit: " + str(long_profit))
    print("Long Loss: " + str(long_loss))
    print("Long Total: " + str(long_total))
    print("Long Success Rate: " + str(long_success_rate))
    print("Long Positive PnL: " + str(long_positive_pnl))
    print("Long Negative PnL: " + str(long_negative_pnl))
    print("Long PnL: " + str(long_pnl))

    print("-----")

    print("Profit: " + str(profit))
    print("Loss: " + str(loss))
    print("Total: " + str(total))
    print("Success Rate: " + str(success_rate))
    print("Positive PnL: " + str(positive_pnl))
    print("Negative PnL: " + str(negative_pnl))
    print("PnL: " + str(pnl))

    '''
    figure = graph.Figure(data=[graph.Candlestick(x=meta_btc_time[t_0:],
                                                  open=meta_btc_open[t_0:], high=meta_btc_high[t_0:],
                                                  low=meta_btc_low[t_0:], close=meta_btc_close[t_0:])])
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

##################################################


# Kelly's Criterion
##################################################


##################################################


# Playground
##################################################

trade(40000, 80000, 180, 1, 6, 7, 0.1)


##################################################
