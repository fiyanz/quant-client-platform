//+------------------------------------------------------------------+
//|                                                   RiskManager.mqh |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property strict

#ifndef MACRO_RISKMANAGER_MQH
#define MACRO_RISKMANAGER_MQH

class CRiskManager {
public:
    double CalcLotSize(string symbol, double slDistPoints, double riskPercent) {
        double balance = AccountInfoDouble(ACCOUNT_BALANCE);
        double freeMargin = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
        double riskAmount = balance * (riskPercent / 100.0);
        double tickValue = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE);
        double tickSize = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_SIZE);
        double point = Point();
        double stepLot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);

        // Point() is 0 on some feeds/offline quotes. Dividing by it produced
        // DBL_MAX lot sizes that CalcFixedLot then clamped to SYMBOL_VOLUME_MAX,
        // i.e. the risk cap silently became "maximum position".
        if(tickSize == 0 || tickValue == 0 || slDistPoints == 0 || point == 0) {
            Print("CalcLotSize: symbol data unavailable (", symbol, "), falling back to min lot.");
            return SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
        }
        if(riskPercent <= 0 || riskAmount <= 0) return 0.0;

        // Points covered by one tick. Named for what it is: the old name
        // ("pointsPerTick") read as the inverse of what it actually holds.
        double pointsPerTick = tickSize / point;
        if(pointsPerTick <= 0) return SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);

        double ticksToStop = slDistPoints / pointsPerTick;
        double lossPerLot = ticksToStop * tickValue;
        if(lossPerLot <= 0) return SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);

        double lotSize = CalcFixedLot(symbol, riskAmount / lossPerLot);

        // Never size a position the account cannot actually open.
        double marginRequired = 0.0;
        if(OrderCalcMargin(ORDER_TYPE_BUY, symbol, lotSize,
                           SymbolInfoDouble(symbol, SYMBOL_ASK), 0.0,
                           0.0, 0.0, SYMBOL_CALC_MODE_FOREX)) {
            marginRequired = AccountFreeMarginCheck(symbol, ORDER_TYPE_BUY, lotSize);
            if(marginRequired < 0) {
                Print("CalcLotSize: insufficient free margin, reducing lot size.");
                lotSize = CalcFixedLot(symbol, lotSize * (freeMargin / -marginRequired) * 0.9);
            }
        }

        if(stepLot > 0 && lotSize > 0) lotSize = MathFloor(lotSize / stepLot) * stepLot;
        return lotSize;
    }

    double CalcFixedLot(string symbol, double lotSize) {
        double minLot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
        double maxLot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);
        double stepLot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);
        
        lotSize = MathRound(lotSize / stepLot) * stepLot;
        if(lotSize < minLot) lotSize = minLot;
        if(lotSize > maxLot) lotSize = maxLot;
        
        return lotSize;
    }

    int GetOpenPositionCount(string symbol, int magic, int type = -1) {
        int count = 0;
        for(int i = OrdersTotal() - 1; i >= 0; i--) {
            if(OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) {
                if(OrderSymbol() == symbol && OrderMagicNumber() == magic) {
                    if(type == -1 || OrderType() == type) {
                        count++;
                    }
                }
            }
        }
        return count;
    }

    bool CanOpenTrade(string symbol, int magic, bool oneTradeAtATime) {
        if(!oneTradeAtATime) return true;
        return GetOpenPositionCount(symbol, magic) == 0;
    }

    void ClosePositionsByType(string symbol, int magic, int type) {
        for(int i = OrdersTotal() - 1; i >= 0; i--) {
            if(OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) {
                if(OrderSymbol() == symbol && OrderMagicNumber() == magic && OrderType() == type) {
                    bool res = OrderClose(OrderTicket(), OrderLots(), type == OP_BUY ? Bid : Ask, 10, clrNONE);
                }
            }
        }
    }

    void ManageBreakEven(string symbol, int magic, double bePoints, double beOffsetPoints) {
        for(int i = 0; i < OrdersTotal(); i++) {
            if(OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) {
                if(OrderSymbol() == symbol && OrderMagicNumber() == magic) {
                    if(OrderType() == OP_BUY) {
                        if(Bid - OrderOpenPrice() >= bePoints * Point() && OrderStopLoss() < OrderOpenPrice() + beOffsetPoints * Point()) {
                            bool res = OrderModify(OrderTicket(), OrderOpenPrice(), OrderOpenPrice() + beOffsetPoints * Point(), OrderTakeProfit(), 0, clrNONE);
                        }
                    } else if(OrderType() == OP_SELL) {
                        if(OrderOpenPrice() - Ask >= bePoints * Point() && (OrderStopLoss() == 0 || OrderStopLoss() > OrderOpenPrice() - beOffsetPoints * Point())) {
                            bool res = OrderModify(OrderTicket(), OrderOpenPrice(), OrderOpenPrice() - beOffsetPoints * Point(), OrderTakeProfit(), 0, clrNONE);
                        }
                    }
                }
            }
        }
    }

    void ManageTrailing(string symbol, int magic, double trailStartPoints, double trailDistPoints, double trailStepPoints) {
        for(int i = 0; i < OrdersTotal(); i++) {
            if(OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) {
                if(OrderSymbol() == symbol && OrderMagicNumber() == magic) {
                    if(OrderType() == OP_BUY) {
                        if(Bid - OrderOpenPrice() >= trailStartPoints * Point()) {
                            double newSL = Bid - trailDistPoints * Point();
                            if(newSL > OrderStopLoss() + trailStepPoints * Point()) {
                                bool res = OrderModify(OrderTicket(), OrderOpenPrice(), newSL, OrderTakeProfit(), 0, clrNONE);
                            }
                        }
                    } else if(OrderType() == OP_SELL) {
                        if(OrderOpenPrice() - Ask >= trailStartPoints * Point()) {
                            double newSL = Ask + trailDistPoints * Point();
                            if(OrderStopLoss() == 0 || newSL < OrderStopLoss() - trailStepPoints * Point()) {
                                bool res = OrderModify(OrderTicket(), OrderOpenPrice(), newSL, OrderTakeProfit(), 0, clrNONE);
                            }
                        }
                    }
                }
            }
        }
    }

    void ManageSteppedTrailing(string symbol, int magic, double beTrigger, double step1Trigger, double step1Lock, double step2Trigger, double step2Lock, double stepInc) {
        for(int i = 0; i < OrdersTotal(); i++) {
            if(OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) {
                if(OrderSymbol() == symbol && OrderMagicNumber() == magic) {
                    if(OrderType() == OP_BUY) {
                        double profitPts = (Bid - OrderOpenPrice()) / Point();
                        double slPts = (OrderStopLoss() - OrderOpenPrice()) / Point();
                        
                        double newLockPts = 0;
                        if(profitPts >= step2Trigger) newLockPts = step2Lock + MathFloor((profitPts - step2Trigger)/stepInc) * stepInc;
                        else if(profitPts >= step1Trigger) newLockPts = step1Lock;
                        else if(profitPts >= beTrigger) newLockPts = 0; // BE
                        
                        if(newLockPts > slPts || OrderStopLoss() == 0) {
                            double newSL = OrderOpenPrice() + newLockPts * Point();
                            bool res = OrderModify(OrderTicket(), OrderOpenPrice(), newSL, OrderTakeProfit(), 0, clrNONE);
                        }
                    } else if(OrderType() == OP_SELL) {
                        double profitPts = (OrderOpenPrice() - Ask) / Point();
                        double slPts = (OrderOpenPrice() - OrderStopLoss()) / Point();
                        if(OrderStopLoss() == 0) slPts = -999999;
                        
                        double newLockPts = 0;
                        if(profitPts >= step2Trigger) newLockPts = step2Lock + MathFloor((profitPts - step2Trigger)/stepInc) * stepInc;
                        else if(profitPts >= step1Trigger) newLockPts = step1Lock;
                        else if(profitPts >= beTrigger) newLockPts = 0;
                        
                        if(newLockPts > slPts) {
                            double newSL = OrderOpenPrice() - newLockPts * Point();
                            bool res = OrderModify(OrderTicket(), OrderOpenPrice(), newSL, OrderTakeProfit(), 0, clrNONE);
                        }
                    }
                }
            }
        }
    }
};

#endif
