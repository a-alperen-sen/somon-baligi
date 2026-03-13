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

with open('data.csv') as csv_file:
    meta_data = list(csv.reader(csv_file))

time_offset = float(meta_data[0][0])

for row in meta_data:
    meta_btc_time.append((float(row[0]) - time_offset) / 60)
    meta_btc_open.append(float(row[1]))
    meta_btc_high.append(float(row[2]))
    meta_btc_low.append(float(row[3]))
    meta_btc_close.append(float(row[4]))


##################################################


# Get Data
##################################################

def get_data(number_of_candles, candle_interval, t_0):
    dt = number_of_candles * candle_interval
    data = meta_data[(t_0 - dt):t_0]

    btc_time = []
    btc_open = []
    btc_high = []
    btc_low = []
    btc_close = []

    high = -sys.maxsize
    low = sys.maxsize

    for t in range(dt):
        if float(data[t][2]) > high:
            high = float(data[t][2])

        if float(data[t][3]) < low:
            low = float(data[t][3])

        if (t + 1) % candle_interval == 0:
            btc_time.append((float(data[t][0]) - time_offset) / 60)
            btc_open.append(float(data[t - candle_interval + 1][1]))
            btc_high.append(high)
            btc_low.append(low)
            btc_close.append(float(data[t][4]))
            high = -sys.maxsize
            low = sys.maxsize

    line = numpy.linspace(t_0 - dt, t_0)

    return btc_time, btc_open, btc_high, btc_low, btc_close, line


##################################################


# Regression
##################################################

def regression(degree, offset_coefficient):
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

    return btc_high_regression, btc_close_regression, btc_low_regression


##################################################


# Trading Strategy
##################################################

t_0 = 200000
stop_loss = 0.05

short_signal = False
short_position = False

long_signal = False
long_position = False

open_positions = []
closed_positions = []

profit = 0
loss = 0
t = t_0

while t < meta_btc_time[-1]:
    btc_time, btc_open, btc_high, btc_low, btc_close, line = get_data(480, 5, t)
    btc_high_regression, btc_close_regression, btc_low_regression = regression(3, 0.5)

    if short_position and meta_btc_high[t - 1] > open_positions[0]["stop_loss"]:
        open_positions[0]["exit_time"] = meta_btc_time[t - 1]
        open_positions[0]["exit_price"] = open_positions[0]["stop_loss"]
        open_positions[0]["PnL"] = -(stop_loss * 100)
        closed_positions.append(open_positions[0])
        short_position = False
        loss += 1
        del open_positions[0]

    if short_position and meta_btc_low[t - 1] < btc_close_regression(t - 1):
        open_positions[0]["exit_time"] = meta_btc_time[t - 1]
        open_positions[0]["exit_price"] = btc_close_regression(t - 1)
        open_positions[0]["PnL"] = ((open_positions[0]["entry_price"] / open_positions[0]["exit_price"]) - 1) * 100
        closed_positions.append(open_positions[0])
        short_position = False
        if open_positions[0]["PnL"] >= 0:
            profit += 1
        else:
            loss += 1
        del open_positions[0]

    if long_position and meta_btc_low[t - 1] < open_positions[0]["stop_loss"]:
        open_positions[0]["exit_time"] = meta_btc_time[t - 1]
        open_positions[0]["exit_price"] = open_positions[0]["stop_loss"]
        open_positions[0]["PnL"] = -(stop_loss * 100)
        closed_positions.append(open_positions[0])
        long_position = False
        loss += 1
        del open_positions[0]

    if long_position and meta_btc_high[t - 1] > btc_close_regression(t - 1):
        open_positions[0]["exit_time"] = meta_btc_time[t - 1]
        open_positions[0]["exit_price"] = btc_close_regression(t - 1)
        open_positions[0]["PnL"] = ((open_positions[0]["exit_price"] / open_positions[0]["entry_price"]) - 1) * 100
        closed_positions.append(open_positions[0])
        long_position = False
        if open_positions[0]["PnL"] >= 0:
            profit += 1
        else:
            loss += 1
        del open_positions[0]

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

total = profit + loss

print(closed_positions)
print("Profit: " + str(profit))
print("Loss: " + str(loss))
print("Total: " + str(total))

##################################################


# Kelly's Criterion
##################################################


##################################################


# Playground
##################################################


##################################################
