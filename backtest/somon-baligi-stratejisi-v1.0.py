# -*- coding: utf-8 -*-
"""
Created a long time ago.

@author: A. Alperen SEN & Emre YILMAZ
"""


# Libraries
##################################################

import csv
import numpy
import warnings

import matplotlib.pyplot as plot
import plotly.graph_objects as graph   # type: ignore

##################################################


# Quality of Life
##################################################

warnings.simplefilter('ignore', numpy.RankWarning)

##################################################


# Somon Baligi Stratejisi
##################################################

class SomonBaligi:
    def __init__(self, number_of_candles, degree, offset_coefficient, stop_loss, tolerance):
        # Parameters
        ##################################################
        self.number_of_candles = number_of_candles
        self.degree = degree
        self.offset_coefficient = offset_coefficient
        self.stop_loss = stop_loss
        ##################################################

        # Analytics
        ##################################################
        self.balance = 1
        self.balances = []

        self.stop_loss_orders = []

        self.high_offset_percentage = []
        self.low_offset_percentage = []

        self.short_profit = 0
        self.short_loss = 0
        self.short_positive_pnl = 0
        self.short_negative_pnl = 0

        self.long_profit = 0
        self.long_loss = 0
        self.long_positive_pnl = 0
        self.long_negative_pnl = 0
        ##################################################

        # Trade
        ##################################################
        self.t_0 = 0
        self.t = 0
        self.t_f = 0

        self.maker_fee = 0.00018
        self.taker_fee = 0.00045

        self.short_signal = False
        self.long_signal = False

        self.short_position = False
        self.long_position = False

        self.open_positions = []
        self.closed_positions = []

        self.meta_data = []
        self.data = []
        ##################################################

        # Plot
        ##################################################
        self.meta_btc_time_regression = []
        self.meta_btc_high_regression = []
        self.meta_btc_close_regression = []
        self.meta_btc_low_regression = []

        self.btc_time_regression = None
        self.btc_high_regression = None
        self.btc_close_regression = None
        self.btc_low_regression = None
        ##################################################

        # Experimental
        ##################################################
        self.tolerance = tolerance
        ##################################################

    def read_meta_data(self, csv_file):
        meta_btc_time = []
        meta_btc_open = []
        meta_btc_high = []
        meta_btc_low = []
        meta_btc_close = []

        with open(csv_file) as file:
            meta_data = list(csv.reader(file))

        meta_data.pop(0)

        time_offset = float(meta_data[0][0])

        for row in meta_data:
            meta_btc_time.append((float(row[0]) - time_offset) / 60)
            meta_btc_open.append(float(row[1]))
            meta_btc_high.append(float(row[2]))
            meta_btc_low.append(float(row[3]))
            meta_btc_close.append(float(row[4]))

        self.meta_data = [meta_btc_time, meta_btc_open, meta_btc_high, meta_btc_low, meta_btc_close]

    def read_meta_data_reverse(self, csv_file):
        meta_btc_time = []
        meta_btc_open = []
        meta_btc_high = []
        meta_btc_low = []
        meta_btc_close = []

        with open(csv_file) as file:
            meta_data = list(csv.reader(file))

        meta_data.pop(0)

        time_offset = float(meta_data[0][0])

        for row in range(len(meta_data)):
            meta_btc_time.append((float(meta_data[row][0]) - time_offset) / 60)
            meta_btc_open.append(float(meta_data[-(row + 1)][4]))
            meta_btc_high.append(float(meta_data[-(row + 1)][2]))
            meta_btc_low.append(float(meta_data[-(row + 1)][3]))
            meta_btc_close.append(float(meta_data[-(row + 1)][1]))

        self.meta_data = [meta_btc_time, meta_btc_open, meta_btc_high, meta_btc_low, meta_btc_close]

    def set_trading_interval(self, t_0=None, t_f=None):
        self.t_0 = self.number_of_candles if t_0 is None else t_0
        self.t = self.number_of_candles if t_0 is None else t_0
        self.t_f = int(self.meta_data[0][-1]) if t_f is None else t_f

    def read_data(self):
        btc_time = self.meta_data[0][(self.t - self.number_of_candles):self.t]
        btc_open = self.meta_data[1][(self.t - self.number_of_candles):self.t]
        btc_high = self.meta_data[2][(self.t - self.number_of_candles):self.t]
        btc_low = self.meta_data[3][(self.t - self.number_of_candles):self.t]
        btc_close = self.meta_data[4][(self.t - self.number_of_candles):self.t]

        self.data = [btc_time, btc_open, btc_high, btc_low, btc_close]

    def regression(self):
        high_offset = self.offset_coefficient * (sum(self.data[2]) - sum(self.data[4])) / len(self.data[0])
        low_offset = self.offset_coefficient * (sum(self.data[4]) - sum(self.data[3])) / len(self.data[0])
        offset_btc_high = [x + high_offset for x in self.data[2]]
        offset_btc_low = [x - low_offset for x in self.data[3]]

        self.high_offset_percentage.append(((high_offset + self.data[2][-1] - self.data[4][-1]) / self.data[4][-1]) * 100)
        self.low_offset_percentage.append(((low_offset + self.data[4][-1] - self.data[3][-1]) / self.data[4][-1]) * 100)

        self.btc_time_regression = numpy.linspace(self.t - self.number_of_candles, self.t)
        self.btc_high_regression = numpy.poly1d(numpy.polyfit(self.data[0], offset_btc_high, self.degree))
        self.btc_close_regression = numpy.poly1d(numpy.polyfit(self.data[0], self.data[4], self.degree))
        self.btc_low_regression = numpy.poly1d(numpy.polyfit(self.data[0], offset_btc_low, self.degree))

        self.meta_btc_time_regression.append(self.t - 1)
        self.meta_btc_high_regression.append(self.btc_high_regression(self.t - 1))
        self.meta_btc_close_regression.append(self.btc_close_regression(self.t - 1))
        self.meta_btc_low_regression.append(self.btc_low_regression(self.t - 1))

    def plot_regression(self):
        fig = graph.Figure(data=[graph.Candlestick(x=self.data[0],
                                                   open=self.data[1],
                                                   high=self.data[2],
                                                   low=self.data[3],
                                                   close=self.data[4])])
        fig.add_scatter(x=self.btc_time_regression, y=self.btc_high_regression(self.btc_time_regression), mode='lines')
        fig.add_scatter(x=self.btc_time_regression, y=self.btc_close_regression(self.btc_time_regression), mode='lines')
        fig.add_scatter(x=self.btc_time_regression, y=self.btc_low_regression(self.btc_time_regression), mode='lines')
        fig.show()

    def short_open_position(self):
        position = {'order_type': 'Short', 'entry_time': self.meta_data[0][self.t - 1], 'exit_time': 'N/A',
                    'entry_price': self.btc_high_regression(self.t - 1), 'exit_price': 'N/A',
                    'stop_loss': self.btc_high_regression(self.t - 1) * (1 + self.stop_loss), 'PnL': 'N/A'}
        self.open_positions.append(position)
        self.short_position = True
        self.short_signal = False
        self.long_signal = False

        self.balance *= 1 - self.taker_fee

    def short_stop_loss(self):
        self.open_positions[0]['exit_time'] = self.meta_data[0][self.t - 1]
        self.open_positions[0]['exit_price'] = self.open_positions[0]['stop_loss']
        self.open_positions[0]['PnL'] = -(self.stop_loss * 100)
        self.closed_positions.append(self.open_positions[0])
        self.short_position = False

        self.short_loss += 1
        self.short_negative_pnl += self.open_positions[0]['PnL']
        self.balance *= (1 + self.open_positions[0]['PnL'] / 100) * (1 - self.taker_fee)
        self.stop_loss_orders.append(self.open_positions[0])

        del self.open_positions[0]

    def short_take_profit(self):
        self.open_positions[0]['exit_time'] = self.meta_data[0][self.t - 1]
        self.open_positions[0]['exit_price'] = self.btc_close_regression(self.t - 1)
        self.open_positions[0]['PnL'] = (1 - (self.open_positions[0]['exit_price'] / self.open_positions[0]['entry_price'])) * 100
        self.closed_positions.append(self.open_positions[0])
        self.short_position = False

        if self.open_positions[0]['PnL'] >= 0:
            self.short_profit += 1
            self.short_positive_pnl += self.open_positions[0]['PnL']
        else:
            self.short_loss += 1
            self.short_negative_pnl += self.open_positions[0]['PnL']

        self.balance *= (1 + self.open_positions[0]['PnL'] / 100) * (1 - self.maker_fee)

        del self.open_positions[0]

    def long_open_position(self):
        position = {'order_type': 'Long', 'entry_time': self.meta_data[0][self.t - 1], 'exit_time': 'N/A',
                    'entry_price': self.btc_low_regression(self.t - 1), 'exit_price': 'N/A',
                    'stop_loss': self.btc_low_regression(self.t - 1) * (1 - self.stop_loss), 'PnL': 'N/A'}
        self.open_positions.append(position)
        self.long_position = True
        self.short_signal = False
        self.long_signal = False

        self.balance *= 1 - self.taker_fee

    def long_stop_loss(self):
        self.open_positions[0]['exit_time'] = self.meta_data[0][self.t - 1]
        self.open_positions[0]['exit_price'] = self.open_positions[0]['stop_loss']
        self.open_positions[0]['PnL'] = -(self.stop_loss * 100)
        self.closed_positions.append(self.open_positions[0])
        self.long_position = False

        self.long_loss += 1
        self.long_negative_pnl += self.open_positions[0]['PnL']
        self.balance *= (1 + self.open_positions[0]['PnL'] / 100) * (1 - self.taker_fee)
        self.stop_loss_orders.append(self.open_positions[0])

        del self.open_positions[0]

    def long_take_profit(self):
        self.open_positions[0]['exit_time'] = self.meta_data[0][self.t - 1]
        self.open_positions[0]['exit_price'] = self.btc_close_regression(self.t - 1)
        self.open_positions[0]['PnL'] = ((self.open_positions[0]['exit_price'] / self.open_positions[0]['entry_price']) - 1) * 100
        self.closed_positions.append(self.open_positions[0])
        self.long_position = False

        if self.open_positions[0]['PnL'] >= 0:
            self.long_profit += 1
            self.long_positive_pnl += self.open_positions[0]['PnL']
        else:
            self.long_loss += 1
            self.long_negative_pnl += self.open_positions[0]['PnL']

        self.balance *= (1 + self.open_positions[0]['PnL'] / 100) * (1 - self.maker_fee)

        del self.open_positions[0]

    def analytics(self):
        short_total = self.short_profit + self.short_loss
        short_success_rate = round(self.short_profit / short_total, 2) if short_total != 0 else 'N/A'
        average_short_positive_pnl = round(self.short_positive_pnl / self.short_profit, 2) if self.short_profit != 0 else 'N/A'
        average_short_negative_pnl = round(self.short_negative_pnl / self.short_loss, 2) if self.short_loss != 0 else 'N/A'
        short_pnl = round(self.short_positive_pnl + self.short_negative_pnl, 2)

        long_total = self.long_profit + self.long_loss
        long_success_rate = round(self.long_profit / long_total, 2) if long_total != 0 else 'N/A'
        average_long_positive_pnl = round(self.long_positive_pnl / self.long_profit, 2) if self.long_profit != 0 else 'N/A'
        average_long_negative_pnl = round(self.long_negative_pnl / self.long_loss, 2) if self.long_loss != 0 else 'N/A'
        long_pnl = round(self.long_positive_pnl + self.long_negative_pnl, 2)

        profit = self.short_profit + self.long_profit
        loss = self.short_loss + self.long_loss
        total = short_total + long_total
        success_rate = round(profit / total, 2) if total != 0 else 'N/A'
        positive_pnl = round(self.long_positive_pnl + self.short_positive_pnl, 2)
        negative_pnl = round(self.long_negative_pnl + self.short_negative_pnl, 2)
        average_positive_pnl = round(positive_pnl / profit, 2) if profit != 0 else 'N/A'
        average_negative_pnl = round(negative_pnl / loss, 2) if loss != 0 else 'N/A'
        pnl = round(short_pnl + long_pnl, 2)

        average_high_offset_percentage = round(sum(self.high_offset_percentage) / len(self.high_offset_percentage), 2)
        average_low_offset_percentage = round(sum(self.low_offset_percentage) / len(self.low_offset_percentage), 2)

        if len(self.closed_positions) != 0:
            position_durations = [p['exit_time'] - p['entry_time'] for p in self.closed_positions]
            average_position_duration = round(sum(position_durations) / len(position_durations), 2)
        else:
            average_position_duration = 'N/A'

        print('-----')

        for order in self.stop_loss_orders:
            print(order)

        print('Number of Stop Loss Orders: ' + str(len(self.stop_loss_orders)))

        print('-----')

        print('Average High Offset Percentage: ' + str(average_high_offset_percentage))
        print('Average Low Offset Percentage: ' + str(average_low_offset_percentage))
        print('Average Position Duration: ' + str(average_position_duration))

        print('-----')

        print('Short Profit: ' + str(self.short_profit))
        print('Short Loss: ' + str(self.short_loss))
        print('Short Total: ' + str(short_total))
        print('Short Success Rate: ' + str(short_success_rate))
        print('Short Positive PnL: ' + str(round(self.short_positive_pnl, 2)))
        print('Short Negative PnL: ' + str(round(self.short_negative_pnl, 2)))
        print('Average Short Positive PnL: ' + str(average_short_positive_pnl))
        print('Average Short Negative PnL: ' + str(average_short_negative_pnl))
        print('Short PnL: ' + str(short_pnl))

        print('-----')

        print('Long Profit: ' + str(self.long_profit))
        print('Long Loss: ' + str(self.long_loss))
        print('Long Total: ' + str(long_total))
        print('Long Success Rate: ' + str(long_success_rate))
        print('Long Positive PnL: ' + str(round(self.long_positive_pnl, 2)))
        print('Long Negative PnL: ' + str(round(self.long_negative_pnl, 2)))
        print('Average Positive PnL: ' + str(average_long_positive_pnl))
        print('Average Negative PnL: ' + str(average_long_negative_pnl))
        print('Long PnL: ' + str(long_pnl))

        print('-----')

        print('Profit: ' + str(profit))
        print('Loss: ' + str(loss))
        print('Total: ' + str(total))
        print('Success Rate: ' + str(success_rate))
        print('Positive PnL: ' + str(positive_pnl))
        print('Negative PnL: ' + str(negative_pnl))
        print('Average Positive PnL: ' + str(average_positive_pnl))
        print('Average Negative PnL: ' + str(average_negative_pnl))
        print('PnL: ' + str(pnl))

        print('-----')

        print('Balance Multiplied by ' + str(round(self.balance, 4)))

        plot.plot(self.meta_data[0][self.t_0:self.t_f], self.balances)
        plot.show()

    def get_number_of_positions(self):
        return self.short_profit + self.short_loss + self.long_profit + self.long_loss

    def get_pnl(self):
        return round(self.short_positive_pnl + self.short_negative_pnl + self.short_positive_pnl + self.short_negative_pnl, 2)

    def plot_trades(self):
        fig = graph.Figure(data=[graph.Candlestick(x=self.meta_data[0][self.t_0:self.t_f],
                                                   open=self.meta_data[1][self.t_0:self.t_f],
                                                   high=self.meta_data[2][self.t_0:self.t_f],
                                                   low=self.meta_data[3][self.t_0:self.t_f],
                                                   close=self.meta_data[4][self.t_0:self.t_f])])
        fig.add_scatter(x=self.meta_btc_time_regression, y=self.meta_btc_high_regression, mode='lines')
        fig.add_scatter(x=self.meta_btc_time_regression, y=self.meta_btc_close_regression, mode='lines')
        fig.add_scatter(x=self.meta_btc_time_regression, y=self.meta_btc_low_regression, mode='lines')

        for p in self.closed_positions:
            if p['order_type'] == 'Short':
                fig.add_annotation(x=p['entry_time'], y=p['entry_price'], text='Short', showarrow=False, yshift=10)
                fig.add_annotation(x=p['exit_time'], y=p['exit_price'], text='Short_Close', showarrow=False, yshift=10)

            if p['order_type'] == 'Long':
                fig.add_annotation(x=p['entry_time'], y=p['entry_price'], text='Long', showarrow=False, yshift=-10)
                fig.add_annotation(x=p['exit_time'], y=p['exit_price'], text='Long_Close', showarrow=False, yshift=10)

        fig.show()

    def trade(self):
        self.balances.append(self.balance)

        self.read_data()
        self.regression()

        if self.short_position:
            if self.meta_data[2][self.t - 1] > self.open_positions[0]['stop_loss']:
                self.short_stop_loss()

            elif self.meta_data[3][self.t - 1] < self.btc_close_regression(self.t - 1):
                self.short_take_profit()

        elif self.long_position:
            if self.meta_data[3][self.t - 1] < self.open_positions[0]['stop_loss']:
                self.long_stop_loss()

            elif self.meta_data[2][self.t - 1] > self.btc_close_regression(self.t - 1):
                self.long_take_profit()

        else:
            if self.short_signal:
                if self.meta_data[3][self.t - 1] < self.btc_high_regression(self.t - 1):
                    self.short_open_position()
                    # self.plot_regression()

            else:
                if self.meta_data[4][self.t - 1] > self.btc_high_regression(self.t - 1):
                    self.short_signal = True
                    self.long_signal = False

            if self.long_signal:
                if self.meta_data[2][self.t - 1] > self.btc_low_regression(self.t - 1):
                    self.long_open_position()
                    # self.plot_regression()

            else:
                if self.meta_data[4][self.t - 1] < self.btc_low_regression(self.t - 1):
                    self.short_signal = False
                    self.long_signal = True

    def begin_trade(self):
        while self.t < self.t_f:
            print(self.t)
            self.trade()
            self.t += 1

        self.analytics()
        # self.plot_trades()

    # Experimental
    ##################################################
    def short_verify_with_regression(self):
        btc_time = self.data[0][-10:]
        btc_close = self.data[4][-10:]
        verify_data = [btc_time, [], [], [], btc_close]

        verify_btc_close_regression = numpy.polyfit(verify_data[0], verify_data[4], 1)
        return True if verify_btc_close_regression[0] < verify_data[4][-1] * self.tolerance else False

    def long_verify_with_regression(self):
        btc_time = self.data[0][-10:]
        btc_close = self.data[4][-10:]
        verify_data = [btc_time, [], [], [], btc_close]

        verify_btc_close_regression = numpy.polyfit(verify_data[0], verify_data[4], 1)
        return True if verify_btc_close_regression[0] > - verify_data[4][-1] * self.tolerance else False

    def trade_verify_with_regression(self):
        self.balances.append(self.balance)

        self.read_data()
        self.regression()

        if self.short_position:
            if self.meta_data[2][self.t - 1] > self.open_positions[0]['stop_loss']:
                self.short_stop_loss()

            elif self.meta_data[3][self.t - 1] < self.btc_close_regression(self.t - 1):
                self.short_take_profit()

        elif self.long_position:
            if self.meta_data[3][self.t - 1] < self.open_positions[0]['stop_loss']:
                self.long_stop_loss()

            elif self.meta_data[2][self.t - 1] > self.btc_close_regression(self.t - 1):
                self.long_take_profit()

        else:
            if self.short_signal:
                if self.meta_data[3][self.t - 1] < self.btc_high_regression(self.t - 1):
                    if self.short_verify_with_regression():
                        self.short_open_position()
                        # self.plot_regression()
                    else:
                        self.short_signal = False
                        self.long_signal = False

            else:
                if self.meta_data[4][self.t - 1] > self.btc_high_regression(self.t - 1):
                    self.short_signal = True
                    self.long_signal = False

            if self.long_signal:
                if self.meta_data[2][self.t - 1] > self.btc_low_regression(self.t - 1):
                    if self.long_verify_with_regression():
                        self.long_open_position()
                        # self.plot_regression()
                    else:
                        self.short_signal = False
                        self.long_signal = False

            else:
                if self.meta_data[4][self.t - 1] < self.btc_low_regression(self.t - 1):
                    self.short_signal = False
                    self.long_signal = True

    def begin_trade_verify_with_regression(self):
        while self.t < self.t_f:
            print(self.t)
            self.trade_verify_with_regression()
            self.t += 1

        self.analytics()
        # self.plot_trades()
    ##################################################

    # Experimental
    ##################################################
    def short_verify_with_offset(self):
        high_offset = self.btc_high_regression(self.t - 1) - self.btc_close_regression(self.t - 1)
        low_offset = self.btc_close_regression(self.t - 1) - self.btc_low_regression(self.t - 1)

        return True if high_offset - low_offset > - self.data[4][-1] * self.tolerance else False

    def long_verify_with_offset(self):
        high_offset = self.btc_high_regression(self.t - 1) - self.btc_close_regression(self.t - 1)
        low_offset = self.btc_close_regression(self.t - 1) - self.btc_low_regression(self.t - 1)

        return True if low_offset - high_offset > - self.data[4][-1] * self.tolerance else False

    def trade_verify_with_offset(self):
        self.balances.append(self.balance)

        self.read_data()
        self.regression()

        if self.short_position:
            if self.meta_data[2][self.t - 1] > self.open_positions[0]['stop_loss']:
                self.short_stop_loss()

            elif self.meta_data[3][self.t - 1] < self.btc_close_regression(self.t - 1):
                self.short_take_profit()

        elif self.long_position:
            if self.meta_data[3][self.t - 1] < self.open_positions[0]['stop_loss']:
                self.long_stop_loss()

            elif self.meta_data[2][self.t - 1] > self.btc_close_regression(self.t - 1):
                self.long_take_profit()

        else:
            if self.short_signal:
                if self.meta_data[3][self.t - 1] < self.btc_high_regression(self.t - 1):
                    if self.short_verify_with_offset():
                        self.short_open_position()
                        # self.plot_regression()
                    else:
                        self.short_signal = False
                        self.long_signal = False

            else:
                if self.meta_data[4][self.t - 1] > self.btc_high_regression(self.t - 1):
                    self.short_signal = True
                    self.long_signal = False

            if self.long_signal:
                if self.meta_data[2][self.t - 1] > self.btc_low_regression(self.t - 1):
                    if self.long_verify_with_offset():
                        self.long_open_position()
                        # self.plot_regression()
                    else:
                        self.short_signal = False
                        self.long_signal = False

            else:
                if self.meta_data[4][self.t - 1] < self.btc_low_regression(self.t - 1):
                    self.short_signal = False
                    self.long_signal = True

    def begin_trade_verify_with_offset(self):
        while self.t < self.t_f:
            print(self.t)
            self.trade_verify_with_offset()
            self.t += 1

        self.analytics()
        # self.plot_trades()
    ##################################################

##################################################


# Optimization
##################################################
'''
x = []
balances = []

for k in range(0, 35, 5):
    print(k)
    x.append(k)

    somon_baligi = SomonBaligi(180, 2, 16, 0.025, k/10000)

    somon_baligi.read_meta_data('data/60s/binance_perpetual/eth_usdt.csv')
    somon_baligi.set_trading_interval()
    somon_baligi.begin_trade_verify_with_offset()

    balances.append(somon_baligi.balance)

with open('log/optimize_log.txt', 'a') as log_file:
    log_file.write('Method: Verify w/Linear Regression' + '\n')
    log_file.write('Data: data/60s/binance_perpetual/btc_usdt.csv' + '\n')
    log_file.write('##################################################' + '\n')
    log_file.write('\n'.join(str(output) for output in outputs) + '\n')
    log_file.write('##################################################' + '\n')

plot.plot(x, balances)
plot.show()
# '''
'''
iterate = [(i, j, k, l, m)
           for i in [180]
           for j in [2]
           for k in [6, 8, 10]
           for l in [0.005, 0.01, 0.015, 0.02, 0.025]
           for m in [-0.0005, 0, 1]]
outputs = []

for i, j, k, l, m in iterate:
    print(str(i) + ', ' + str(j) + ', ' + str(k) + ', ' + str(l) + ', ' + str(m))

    somon_baligi = SomonBaligi(i, j, k, l, m)

    somon_baligi.read_meta_data('data/60s/binance_perpetual/pepe_usdt.csv')
    somon_baligi.set_trading_interval()
    somon_baligi.begin_trade_verify_with_offset()

    output = {'number_of_candles': i,
              'degree': j,
              'offset_coefficient': k,
              'stop_loss': l,
              'tolerance': m,
              'positions': somon_baligi.get_number_of_positions(),
              'PnL': somon_baligi.get_pnl(),
              'balance': somon_baligi.balance}
    outputs.append(output)

with open('log/optimize_log.txt', 'a') as log_file:
    log_file.write('Method: Verify w/Offset' + '\n')
    log_file.write('Data: data/60s/binance_perpetual/pepe_usdt.csv' + '\n')
    log_file.write('##################################################' + '\n')
    log_file.write('\n'.join(str(output) for output in outputs) + '\n')
    log_file.write('##################################################' + '\n')
# '''
##################################################


# Playground
##################################################
# '''
somon_baligi = SomonBaligi(180, 2, 5, 0.05, -0.002)

somon_baligi.read_meta_data('data/60s/binance-perpetual/people-usdt.csv')
somon_baligi.set_trading_interval()
somon_baligi.begin_trade_verify_with_offset()
# '''
##################################################

# aim for 1.25 percent high and low offset
# try smaller stop loss values
# multiple regression intersections
# multiple offset coefficients
# multiple time intervals
# long term trends
# otomatik log
