# -*- coding: utf-8 -*-
"""
Created a long time ago.

@author: A. Alperen SEN & Emre YILMAZ
"""


# Libraries
##################################################

import hashlib
import hmac
import json
import numpy
# import os
import requests
import sys
import time
import websocket

# import plotly.graph_objects as go   # type: ignore

from urllib.parse import urlencode
##################################################


sys.setrecursionlimit(500)


# API Variables
##################################################

API_KEY = ""
SECRET_KEY = ""

##################################################


# base_url = "https://testnet.binancefuture.com"
base_url = "https://fapi.binance.com"
headers = {'X-MBX-APIKEY': API_KEY}


# Regression Line Parameters
##################################################

degree = 6
bars = 480
offset_coefficient = 7
stop_loss = 0.1

##################################################


# Trading Strategy Variables
##################################################

ticker = 'BTCUSDT'
leverage = 4
d_between_stop_limit_orders = 0.00004  #Henüz bunu koda geçirmedim, elle yazdım
active_order_size = 0
entry_size_percentage = 0.5  #bunu da eklicez daha hay aq

##################################################


class Orders():
    def __init__(self, order_id, sl_id, tp_id):
        self.order_id = order_id
        self.stop_loss_id = sl_id
        self.take_profit_id = tp_id

current_Order = Orders(None, None, None)

runtime_t0 = time.time()
lastCandleTime = None
temp_data = None


# Data
##################################################

btc_time = []
btc_open = []
btc_high = []
btc_low = []
btc_close = []

##################################################


#change margin type ekle!!  set to single asset mode!!!!
#Bütün fonksiyonların RecvWindowu artırılabilir. String indices hatası geliyordu eskiden.
#genel olarak bi yavaşız abi
#emirleri kaldırıp yenisini ekliyoruz, ekleyip sonra eskiyi kaldırsak daha iyi olacak.  #Margin insufficient mevzusunu çözmek gerek.
#komisyonlar %0.1 amk ??   Her şey MAKERRR OLMAALI !!!!!!!!


#MultipleOrderCancellamaVeUpdatelemeGelmeli !!!!!!!!!
#Pozisyon büyüklüğü hassasiyeti!!!!
#emir yuvarlarken tek yön olmalı


def error_logger(err):
    with open("error_log.txt", "a") as f:
        f.write(str(err) + " ---- Timestamp: " + str(time.time()) + "\n")


def signer(params):
    query_string = urlencode(params)
    return hmac.new(SECRET_KEY.encode('utf-8'), query_string.encode('utf-8'), hashlib.sha256).hexdigest()


def get_quantity_precision_and_decimal_number():
    path_candle = "/fapi/v1/exchangeInfo"
    r = requests.get(base_url + path_candle, headers=headers)
    if r.status_code == 200:
        for s in r.json()["symbols"]:
            if s["symbol"] == ticker:
                return s["quantityPrecision"], len(str(s["filters"][0]["tickSize"].rstrip("0")).split(".")[1])
    else:
        error_logger(r.json())
        print("Cannot Fetch Exchange Info")


def set_leverage(l):
    path_order = "/fapi/v1/leverage"
    params = {
        'symbol': ticker,
        'leverage': l,
        'timestamp': int(time.time() * 1000),
    }
    params['signature'] = signer(params)
    r = requests.post(base_url + path_order, headers=headers, params=params)

    if r.status_code == 200:
        return True
    else:
        print(r.json())
        error_logger(r.json())
        return False


def get_balance():
    path_order = "/fapi/v2/balance"
    params = {
        'timestamp': int(time.time() * 1000)
    }
    params['signature'] = signer(params)
    r = requests.get(base_url + path_order, headers=headers, params=params)
    data = r.json()
    if r.status_code == 200:
        data = r.json()
        for y in data:
            if y["asset"] == "USDT":
                return round(float(y["balance"]), 2)
    else:
        print(r.json())
        error_logger(r.json())
        return False


def update_candle_data(length):
    global btc_time, btc_open, btc_high, btc_low, btc_close, lastCandleTime, temp_data
    path_candle = "/fapi/v1/klines"
    params = {
        'interval': '1m',
        'symbol': ticker,
        'limit': length
    }
    r = requests.get(base_url + path_candle, headers=headers, params=params)

    if r.status_code == 200:
        price_data = r.json()
        btc_time, btc_open, btc_high, btc_low, btc_close = ([] for x in range(5))

        for row in price_data[:-1]:
            btc_time.append(int(row[0]))
            btc_open.append(float(row[1]))
            btc_high.append(float(row[2]))
            btc_low.append(float(row[3]))
            btc_close.append(float(row[4]))

        lastCandleTime = price_data[-1][0]
        temp_data = {"t": price_data[-2][0], "o": price_data[-2][1], "h": price_data[-2][2], "l": price_data[-2][3],
                     "c": price_data[-2][4]}
    else:
        error_logger(r.json())
    return True


def create_limit_order(side, quantity, entry_price, return_params = False):
    global current_Order, active_order_size
    path_order = "/fapi/v1/order"
    params = {
        'symbol': ticker,
        'side': side,  #BUY/SELL
        'type': 'LIMIT',
        'price': str(entry_price),
        'quantity': str(quantity),
        'timeInForce': 'GTC',
        'timestamp': int(time.time() * 1000),
        'recvWindow': 10000
    }
    if not return_params:
        params['signature'] = signer(params)
        r = requests.post(base_url + path_order, headers=headers, params=params)

        if r.status_code == 200:
            if current_Order.order_id:
                data = r.json()
                return data["orderId"]
            else:
                print(r.json())
                error_logger(r.json())
                return False
        else:
            print(r.json())
            error_logger(r.json())
            return False
    else:
        del params["recvWindow"]
        del params["timestamp"]
        return params


#Bunu program başlamadan önce açık olan pozlardan çıkmak için kullanıyoruz
def create_market_order(side, quantity):
    path_order = "/fapi/v1/order"
    params = {
        'symbol': ticker,
        'side': side,  # BUY/SELL
        'type': 'MARKET',
        'reduceOnly': True,
        'quantity': quantity,
        'timestamp': int(time.time() * 1000),
    }
    params['signature'] = signer(params)
    r = requests.post(base_url + path_order, headers=headers, params=params)

    if r.status_code == 200:
        data = r.json()
        return data
    else:
        print(r.json())
        error_logger(r.json())
        return False


def set_stop_loss_order(side, stop_price, return_params = False):
    global temp_take_profit_order_id, current_Order, active_order_size
    path_order = "/fapi/v1/order"
    params = {
        'symbol': ticker,
        'side': side,  # BUY/SELL
        'type': 'STOP_MARKET',
        'stopPrice': str(stop_price),
        'closePosition': "True",
        'timeInForce': 'GTC',
        'timestamp': int(time.time() * 1000),
        'recvWindow': 10000
    }
    if not return_params:
        params['signature'] = signer(params)
        r = requests.post(base_url + path_order, headers=headers, params=params)

        if r.status_code == 200:
            data = r.json()
            return data["orderId"]
        else:
            print(r.json())
            error_logger(r.json())
            return False
    else:
        del params["recvWindow"]
        del params["timestamp"]
        return params


def set_sell_order(size, price, return_params = False):
    global temp_take_profit_order_id, current_Order, active_order_size

    path_order = "/fapi/v1/order"
    params = {
        'symbol': ticker,
        'side': 'SELL',  #BUY/SELL
        'type': 'STOP_MARKET',
        'quantity': str(size),
        'stopPrice': str(price),
        'timeInForce': 'GTC',
        'timestamp': int(time.time() * 1000),
        'recvWindow': 10000
    }
    if not return_params:
        params['signature'] = signer(params)
        r = requests.post(base_url + path_order, headers=headers, params=params)

        if r.status_code == 200:
            data = r.json()
            return data["orderId"]
        else:
            print(r.json())
            error_logger(r.json())
            return False
    else:
        del params["recvWindow"]
        del params["timestamp"]
        return params


def set_buy_order(size, price, return_params = False):
    global temp_stop_loss_order_id, current_Order, active_order_size
    path_order = "/fapi/v1/order"
    params = {
        'symbol': ticker,
        'side': 'BUY',  #BUY/SELL
        'type': 'STOP_MARKET',
        'quantity': str(size),
        'stopPrice': str(price),
        'timeInForce': 'GTC',
        'timestamp': int(time.time() * 1000),
        'recvWindow': 10000
    }
    if not return_params:
        params['signature'] = signer(params)
        r = requests.post(base_url + path_order, headers=headers, params=params)

        if r.status_code == 200:
            data = r.json()
            return data["orderId"]
        else:
            print(r.json())
            error_logger(r.json())
            return False
    else:
        del params["recvWindow"]
        del params["timestamp"]
        return params


def get_open_orders():
    path_order = "/fapi/v1/openOrders"
    params = {
        'symbol': ticker,
        'timestamp': int(time.time() * 1000),
        'recvWindow': 10000
    }
    params['signature'] = signer(params)
    r = requests.get(base_url + path_order, headers=headers, params=params)

    if r.status_code == 200:
        data = r.json()
        return data
    else:
        print(r.json())
        error_logger(r.json())
        return False


def get_open_positions():
    path_order = "/fapi/v2/positionRisk"  #Bundan daha düzgünü olabilir bi ara bak
    params = {
        'symbol': ticker,
        'timestamp': int(time.time() * 1000),
        'recvWindow': 10000
    }
    params['signature'] = signer(params)
    r = requests.get(base_url + path_order, headers=headers, params=params)

    if r.status_code == 200:
        data = r.json()
        return data[0]
    else:
        print(r.json())
        error_logger(r.json())
        return False


def close_all_orders():
    path_order = "/fapi/v1/allOpenOrders"
    params = {
        'symbol': ticker,
        'timestamp': int(time.time() * 1000),
        'recvWindow': 10000
    }
    params['signature'] = signer(params)
    r = requests.delete(base_url + path_order, headers=headers, params=params)
    if r.status_code == 200:
        print("Previous orders closed successfully")
        return True
    else:
        print(r.json())
        error_logger(r.json())
        return False


def close_all_positions():
    pos = get_open_positions()
    if float(pos["positionAmt"]) < 0:
        if create_market_order(side="BUY", quantity=abs(float(pos["positionAmt"]))):
            print("Previous Short position is closed")
            return True
        else:
            error_logger("Error occured while closing position")
            print("Error occured while closing position")
            return False

    elif float(pos["positionAmt"]) > 0:
        if create_market_order(side="SELL", quantity=abs(float(pos["positionAmt"]))):
            print("Previous Long position is closed")
            return True
        else:
            error_logger("Error occured while closing position")
            print("Error occured while closing position")
            return False
    return True


def modify_order(side, orderid, quantity, entryprice):
    if orderid:
        path_order = "/fapi/v1/order"
        params = {
            'orderId': orderid,
            'symbol': ticker,
            'side': side,
            'quantity': quantity,
            'price': entryprice,
            'timestamp': int(time.time() * 1000),
        }
        params['signature'] = signer(params)
        r = requests.put(base_url + path_order, headers=headers, params=params)

        if r.status_code == 200:
            data = r.json()
            return data["orderId"]
        else:
            print(r.json())
            error_logger(r.json())
            return current_Order.take_profit_id
    return False


def open_multiple_orders(ordlist):
    path_order = "/fapi/v1/batchOrders"
    params = {
        'batchOrders': json.dumps(ordlist),
        'timestamp': int(time.time() * 1000),
        'recvWindow': 10000
    }
    params['signature'] = signer(params)
    r = requests.post(base_url + path_order, headers=headers, params=params)

    if r.status_code == 200:
        data = r.json()
        try:
            idlist = [item["orderId"] for item in data]
        except:
            error_logger("Error occured while setting orders!!!")
            return [None,None,None]
        return idlist
    else:
        print(r.json())
        error_logger(r.json())
        return [None,None,None]


# Old Implementation 

# def cancel_order(ordid):
#     if ordid:
#         path_order = "/fapi/v1/order"
#         params = {
#             'orderId': ordid,
#             'symbol': ticker,
#             'timestamp': int(time.time() * 1000),
#         }
#         params['signature'] = signer(params)
#         r = requests.delete(base_url + path_order, headers=headers, params=params)
#
#         if r.status_code == 200:
#             return True
#         else:
#             print(r.json())
#             error_logger(r.json())
#             return False
#     return False


def cancel_multiple_orders(ordlist):
    if ordlist:
        path_order = "/fapi/v1/batchOrders"
        params = {
            'orderIdList': json.dumps(ordlist),
            'symbol': ticker,
            'timestamp': int(time.time() * 1000),
        }
        params['signature'] = signer(params)
        r = requests.delete(base_url + path_order, headers=headers, params=params)
        if r.status_code == 200:
            return True
        else:
            print(r.json())
            error_logger(r.json())
            return False
    return False


def on_message(ws, message):
    global lastCandleTime, temp_data

    data = json.loads(message)
    print(data)

    if lastCandleTime != data["k"]["t"]:
        ws.close()
        print("New Candle Occured... Websocket Connection is Closed Briefly... ")
        lastCandleTime = data["k"]["t"]
        new_candle_handler(temp_data)

    temp_data = data["k"]


def on_error(ws, error):
    print(f"Encountered error. Can not fetch data from socket. Error message: {error}")
    error_logger(error)


def on_close(ws, close_status_code, close_msg):
    print("Connection closed")


def on_open(ws):
    print("Connection opened")


socket = "wss://fstream.binance.com/ws/" + ticker.lower() + "@kline_1m"
ws = websocket.WebSocketApp(socket, on_message=on_message, on_open=on_open, on_close=on_close, on_error=on_error)


def start_stream():
    ws.run_forever()


def calc_reglines():
    index = list(range(0, bars))

    high_offset = offset_coefficient * (sum(btc_high[-bars:]) - sum(btc_close[-bars:])) / len(index)
    low_offset = offset_coefficient * (sum(btc_close[-bars:]) - sum(btc_low[-bars:])) / len(index)

    offset_btc_high = [x + high_offset for x in btc_high[-bars:]]
    offset_btc_low = [x - low_offset for x in btc_low[-bars:]]

    _btc_high_regression = numpy.poly1d(numpy.polyfit(index, offset_btc_high, degree))
    _btc_close_regression = numpy.poly1d(numpy.polyfit(index, btc_close[-bars:], degree))
    _btc_low_regression = numpy.poly1d(numpy.polyfit(index, offset_btc_low, degree))

    return _btc_high_regression, _btc_close_regression, _btc_low_regression


def new_candle_handler(candle):
    print("Trying to add new candle to the dataset...")
    if (candle["t"] - btc_time[-1] == 60000):
        btc_time.append(int(candle["t"]))
        btc_open.append(float(candle["o"]))
        btc_high.append(float(candle["h"]))
        btc_low.append(float(candle["l"]))
        btc_close.append(float(candle["c"]))

        btc_time.pop(0)
        btc_open.pop(0)
        btc_high.pop(0)
        btc_low.pop(0)
        btc_close.pop(0)

        print("New candle has added!")
        strategy_handler()

    elif (btc_time[-1] == candle["t"]):
        strategy_handler()

    else:
        error_logger("Error: Candlestick list has missing data")
        print("Error: Candlestick list has missing data... Trying to Update...")
        update_candle_data(500)
        new_candle_handler(candle)


def order_setter(high_regression_val, predicted_close_regression_val, low_regression_val):
    global current_Order, active_order_size

    print("***********")
    print("Close Value: " + str(btc_close[-1]))
    print("Low Regression Value: " + str(low_regression_val))
    print("Predicted Close Regression Value: " + str(predicted_close_regression_val))
    print("High Regression Value: " + str(high_regression_val))
    print("***********")

    cond = get_open_positions()
    #Short Order Section
    if btc_close[-1] > high_regression_val and cond["positionAmt"] == "0.000":
        print("Short Signal is True")
        # os.system('start C:/Users/emre1/Desktop/btcbacktestdata/tirbüşon.mp3')

        current_Order.order_id = None
        current_Order.stop_loss_id = None
        current_Order.take_profit_id = None

        active_order_size = float(
            str(get_balance() * leverage * entry_size_percentage / high_regression_val)[:2 + quantityPrecision])
        stop_price = round(high_regression_val * (1 + stop_loss), decimalNumber)

        temp_pos_holder = get_open_orders()

        u = [set_sell_order(size=active_order_size, price=high_regression_val, return_params=True),
             set_stop_loss_order(side="BUY", stop_price=stop_price, return_params=True),
             create_limit_order(side="BUY", quantity=active_order_size, entry_price=predicted_close_regression_val, return_params=True)]
        current_Order.order_id, current_Order.stop_loss_id, current_Order.take_profit_id = open_multiple_orders(u)

        if current_Order.order_id:
            cancel_id_list = [pos["orderId"] for pos in temp_pos_holder]
            cancel_multiple_orders(cancel_id_list)

        if current_Order.order_id and current_Order.stop_loss_id and current_Order.take_profit_id:
            print("Short order has been created. TP/SL successfully placed")
        else:
            error_logger("Error occured while placing orders")
            print("Error occured while placing orders")

    #Long Order Section
    if btc_close[-1] < low_regression_val and cond["positionAmt"] == "0.000":
        print("Long signal is True")
        # os.system('start C:/Users/emre1/Desktop/btcbacktestdata/tirbüşon.mp3')

        current_Order.order_id = None
        current_Order.stop_loss_id = None
        current_Order.take_profit_id = None

        active_order_size = float(
            str(get_balance() * leverage * entry_size_percentage / low_regression_val)[:2 + quantityPrecision])
        stop_price = round(low_regression_val * (1 - stop_loss), decimalNumber)

        temp_pos_holder = get_open_orders()

        u = [set_buy_order(size=active_order_size, price=low_regression_val, return_params=True),
            set_stop_loss_order(side="SELL", stop_price=stop_price, return_params=True),
            create_limit_order(side="SELL", quantity=active_order_size, entry_price=predicted_close_regression_val, return_params=True)]
        current_Order.order_id, current_Order.stop_loss_id, current_Order.take_profit_id = open_multiple_orders(u)

        if current_Order.order_id:
            cancel_id_list = [pos["orderId"] for pos in temp_pos_holder]
            cancel_multiple_orders(cancel_id_list)

        if current_Order.order_id and current_Order.stop_loss_id and current_Order.take_profit_id:
            print("Long order has been created. TP/SL successfully placed")
        else:
            error_logger("Error occured while placing orders")
            print("Error occured while placing orders")


def take_profit_updater(close_regression_val):
    global current_Order
    #Set new TP orders for open positions
    pos = get_open_positions()
    if pos["positionAmt"] != "0.000":
        if float(pos["positionAmt"]) < 0:
            current_Order.take_profit_id = modify_order(side="BUY", orderid=current_Order.take_profit_id,
                                                       quantity=active_order_size, entryprice=close_regression_val)

        elif float(pos["positionAmt"]) > 0:
            current_Order.take_profit_id = modify_order(side="SELL", orderid=current_Order.take_profit_id,
                                                       quantity=active_order_size, entryprice=close_regression_val)


def strategy_handler():
    print("Calculating The Regression Lines")
    btc_high_regression, btc_close_regression, btc_low_regression, = calc_reglines()

    high_regression_val = round(btc_high_regression(bars - 1), decimalNumber)
    low_regression_val = round(btc_low_regression(bars - 1), decimalNumber)
    predicted_close_regression_val = round(btc_close_regression(bars), decimalNumber)

    print("Checking for entry signals")
    order_setter(high_regression_val, predicted_close_regression_val, low_regression_val)

    print("Setting new TP orders for open positions if any")
    take_profit_updater(predicted_close_regression_val)


set_leverage(leverage)
quantityPrecision, decimalNumber = get_quantity_precision_and_decimal_number()

update_candle_data(500)

close_all_positions()
close_all_orders()


while True:
    print(str(round((time.time() - runtime_t0) / 60, 2)) + " minutes passed since the start")

    """
    #plot için
    taym = list(range(0, bars))
    fig = go.Figure(data=[go.Candlestick(x=taym, open=btc_open[-bars:], high=btc_high[-bars:], low=btc_low[-bars:],
                                         close=btc_close[-bars:])])
    xee, yee, zee = calc_reglines()
    regclose = []
    reghigh = []
    reglow = []
    for i in taym:
        reghigh.append(xee(i))
        regclose.append(yee(i))
        reglow.append(zee(i))
    fig.add_scatter(x=taym, y=regclose, mode='lines')
    fig.add_scatter(x=taym, y=reghigh, mode='lines')
    fig.add_scatter(x=taym, y=reglow, mode='lines')
    fig.show()
    """

    print("Listening Price Datastream...")
    start_stream()

