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

with open('unNaNData.csv') as csv_file:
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
            btc_open.append(float(data[t - candle_interval + 1][1])) \
                if t + 1 == candle_interval else btc_open.append(float(data[t - candle_interval][4]))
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

t_0 = 180
t_f = meta_btc_time[-1]

stop_loss = 0.1

short_signal = False
short_position = False

long_signal = False
long_position = False

open_positions = []
closed_positions = []

meta_btc_time_regression = []
meta_btc_high_regression = []
meta_btc_close_regression = []
meta_btc_low_regression = []

short_profit = 0
short_loss = 0
short_PnL = 0

long_profit = 0
long_loss = 0
long_PnL = 0

t = t_0

while t < t_f:
    btc_time, btc_open, btc_high, btc_low, btc_close, line = get_data(180, 1, t)
    btc_high_regression, btc_close_regression, btc_low_regression = regression(6, 7)

    meta_btc_time_regression.append(t-1)
    meta_btc_high_regression.append(btc_high_regression(t - 1))
    meta_btc_close_regression.append(btc_close_regression(t - 1))
    meta_btc_low_regression.append(btc_low_regression(t - 1))

    if short_position:
        if meta_btc_high[t - 1] > open_positions[0]["stop_loss"]:
            open_positions[0]["exit_time"] = meta_btc_time[t - 1]
            open_positions[0]["exit_price"] = open_positions[0]["stop_loss"]
            open_positions[0]["PnL"] = -(stop_loss * 100)
            closed_positions.append(open_positions[0])
            short_position = False
            short_loss += 1
            short_PnL += open_positions[0]["PnL"]
            del open_positions[0]

        elif meta_btc_low[t - 1] < btc_close_regression(t - 1):
            open_positions[0]["exit_time"] = meta_btc_time[t - 1]
            open_positions[0]["exit_price"] = btc_close_regression(t - 1)
            open_positions[0]["PnL"] = ((open_positions[0]["entry_price"] / open_positions[0]["exit_price"]) - 1) * 100
            closed_positions.append(open_positions[0])
            short_position = False
            if open_positions[0]["PnL"] >= 0:
                short_profit += 1
            else:
                short_loss += 1
            short_PnL += open_positions[0]["PnL"]
            del open_positions[0]

    elif long_position:
        if meta_btc_low[t - 1] < open_positions[0]["stop_loss"]:
            open_positions[0]["exit_time"] = meta_btc_time[t - 1]
            open_positions[0]["exit_price"] = open_positions[0]["stop_loss"]
            open_positions[0]["PnL"] = -(stop_loss * 100)
            closed_positions.append(open_positions[0])
            long_position = False
            long_loss += 1
            long_PnL += open_positions[0]["PnL"]
            del open_positions[0]

        elif meta_btc_high[t - 1] > btc_close_regression(t - 1):
            open_positions[0]["exit_time"] = meta_btc_time[t - 1]
            open_positions[0]["exit_price"] = btc_close_regression(t - 1)
            open_positions[0]["PnL"] = ((open_positions[0]["exit_price"] / open_positions[0]["entry_price"]) - 1) * 100
            closed_positions.append(open_positions[0])
            long_position = False
            if open_positions[0]["PnL"] >= 0:
                long_profit += 1
            else:
                long_loss += 1
            long_PnL += open_positions[0]["PnL"]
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

long_total = long_profit + long_loss
long_success_rate = long_profit / long_total

profit = short_profit + long_profit
loss = short_loss + long_loss
total = short_total + long_total
success_rate = profit / total
PnL = short_PnL + long_PnL

print("Short Profit: " + str(short_profit))
print("Short Loss: " + str(short_loss))
print("Short Total: " + str(short_total))
print("Short Success Rate: " + str(short_success_rate))
print("Short PnL: " + str(short_PnL))

print("-----")

print("Long Profit: " + str(long_profit))
print("Long Loss: " + str(long_loss))
print("Long Total: " + str(long_total))
print("Long Success Rate: " + str(long_success_rate))
print("Long PnL: " + str(long_PnL))

print("-----")

print("Profit: " + str(profit))
print("Loss: " + str(loss))
print("Total: " + str(total))
print("Success Rate: " + str(success_rate))
print("PnL: " + str(PnL))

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


##################################################
