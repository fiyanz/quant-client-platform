//+------------------------------------------------------------------+
//|                                    Liquidity_Tracker_v3_H1.mq4    |
//| Rule-based SMC EA: WaveTrend + Money Flow + Multi-level Liquidity |
//| Dedicated Timeframe: H1 Swing Edition (MetaTrader 4)              |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property link      "https://github.com/Fiyanz/quant-ea-platform"
#property version   "3.10"
// Version reported to the license API. Must match #property version above,
// otherwise min_version enforcement and per-release statistics are wrong.
#define EA_VERSION    "3.10"
#property description "Dedicated H1 Swing EA for MetaTrader 4"
#property description "Features: Dynamic TP, 50% Partial Close, BE+ Offset, Stepped Trailing"
#property strict

#include <../Include/License/LicenseClient.mqh>
#include <../Include/Strategy/Signals.mqh>
#include <../Include/Strategy/Levels.mqh>
#include <../Include/Risk/RiskManager.mqh>

input string InpLicenseKey = "TRIAL";
input string InpApiUrl = "https://api.yoursite.com";

CLicenseClient *g_license;
CLevelTracker *g_levels;
CWaveTrend *g_wt;
CMoneyFlow *g_mf;
CRiskManager *g_risk;


//======================================================================
//  INPUT PARAMETERS
//======================================================================
input string  InpTradeComment       = "LT v3 H1 MT4";
input double  InpMinConfluenceScore = 0.35;    // Minimum total score to enter (0.35 = WT Dot + confirmation)
input int     InpATRPeriod          = 14;      // ATR Period
input double  InpSL_ATR             = 1.5;     // SL = x * ATR
input double  InpTP_ATR             = 3.0;     // TP = x * ATR (Fallback if Dynamic TP not found)
input bool    InpDynamicTP          = true;    // Target nearest liquidity pool instead of fixed ATR
input bool    InpCloseOpposite      = true;    // Auto-flip: Close SELL immediately if BUY triggers, and vice-versa
input bool    InpIndicatorExit      = true;    // Early Cut Loss: Close trade early on extreme WaveTrend exhaustion / reversal

input string  InpSecRisk            = "--- Profit Locking & Protection ---";
input bool    InpPartialClose       = true;    // Enable 50% Partial Close at Break-Even target
input double  InpPartialPercent     = 50.0;    // Volume % to close at BE trigger
input double  InpBE_ATR             = 0.8;     // Floating profit >= x*ATR to trigger Break-Even
input double  InpBE_Offset_ATR      = 0.2;     // Lock profit: Move SL to Entry + (x*ATR) (Anti-0.00!)

input string  InpSecTrail           = "--- Trailing Stop ---";
input bool    InpUseTrailing        = true;    // Enable Trailing Stop
input double  InpTrailStart_ATR     = 1.2;     // Start trailing after profit >= x*ATR
input double  InpTrailDistance_ATR  = 0.6;     // Distance behind current price (x*ATR)
input double  InpTrailStep_ATR      = 0.1;     // Minimum improvement before SL is modified again

input string  InpSecMoney           = "--- Money Management ---";
input double  InpRiskPercent        = 1.0;     // % equity risked per trade
input int     InpMagic              = 20260920;// Unique Magic Number for H1 MT4
input bool    InpOneTradeAtATime    = true;    // Allow only one trade at a time

input string  InpSecSessions        = "--- Market Sessions (Server Hour 0-23) ---";
input int     InpAsiaStartHour      = 2;       // Tokyo/Asia session start
input int     InpAsiaEndHour        = 8;
input int     InpLondonStartHour    = 9;       // London session start
input int     InpLondonEndHour      = 17;
input int     InpNYStartHour        = 14;      // New York session start
input int     InpNYEndHour          = 22;

input string  InpSecSwings          = "--- H1 Major Swings (PSH/PSL) ---";
input int     InpSwingLeft          = 30;      // Bars left for pivot (30 hours lookback)
input int     InpSwingRight         = 3;       // Bars right for pivot

input string  InpSecWaveTrend       = "--- WaveTrend Oscillator ---";
input int     InpWTChannelLen       = 9;       // Channel length
input int     InpWTAvgLen           = 12;      // Average length
input int     InpWTSigLen           = 3;       // Signal length
input double  InpWTExtreme          = 60.0;    // Extreme level (+60/-60)

input string  InpSecMoneyFlow       = "--- Money Flow ---";
input int     InpMFSmooth1          = 21;      // Flow smooth 1
input int     InpMFSmooth2          = 9;       // Flow smooth 2
input double  InpMFCloseWeight      = 0.5;

input string  InpSecConfluence      = "--- Confluence Weights ---";
input double  InpWeightWaveTrend    = 0.30;
input double  InpWeightMoneyFlow    = 0.25;
input double  InpWeightLevel        = 0.45;
input double  InpLevelProximityATR  = 1.2;     // How close (x ATR) price must be to level

//======================================================================
//  GLOBALS
//======================================================================
datetime lastBarTime = 0;




// Track if an order has already had its partial close executed
int g_partialClosedTickets[100];
int g_partialCount = 0;

bool HasPartialClosed(int ticket)
{
   for(int i = 0; i < g_partialCount; i++)
   {
      if(g_partialClosedTickets[i] == ticket) return true;
   }
   return false;
}

void MarkPartialClosed(int ticket)
{
   if(g_partialCount < 100)
   {
      g_partialClosedTickets[g_partialCount++] = ticket;
   }
}

//======================================================================
//  INIT / DEINIT
//======================================================================
int OnInit() {

   if(Symbol() != "XAUUSD" && Symbol() != "XAUUSDm" && Symbol() != "XAUUSD.m") {
      Print("Invalid Symbol! This EA is for XAUUSD only.");
      return INIT_FAILED;
   }
   
   g_license = new CLicenseClient(InpApiUrl, InpLicenseKey, EA_VERSION);
   if(g_license.Validate() == LIC_INVALID) {
      Print("License Invalid!");
      return INIT_FAILED;
   }
   
   g_levels = new CLevelTracker(InpAsiaStartHour, InpAsiaEndHour, InpLondonStartHour, InpLondonEndHour, InpNYStartHour, InpNYEndHour, InpSwingLeft, InpSwingRight);
   g_wt = new CWaveTrend(InpWTChannelLen, InpWTAvgLen, InpWTSigLen);
   g_mf = new CMoneyFlow(InpMFSmooth1, InpMFSmooth2, InpMFCloseWeight);
   g_risk = new CRiskManager();
   
   EventSetTimer(3 * 3600);

   g_partialCount = 0;
   Print("=== Liquidity Tracker v3 H1 MT4 Initialized on ", Symbol(), " ===");
   Print("Magic: ", InpMagic, " | Risk: ", InpRiskPercent, "% | SL: ", InpSL_ATR, " ATR | TP: ", InpTP_ATR, " ATR");
   Print("Partial Close 50%: ", InpPartialClose, " (Trigger: ", InpBE_ATR, " ATR, Offset: ", InpBE_Offset_ATR, " ATR)");
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason) {
   if(g_license != NULL) delete g_license;
   if(g_levels != NULL) delete g_levels;
   if(g_wt != NULL) delete g_wt;
   if(g_mf != NULL) delete g_mf;
   if(g_risk != NULL) delete g_risk;
   EventKillTimer();

   Comment("");
}

//======================================================================
//  DATA HELPERS
//======================================================================
double GetATR()
{
   return iATR(Symbol(), PERIOD_H1, InpATRPeriod, 1);
}

bool HighLowBetween(int shiftFrom, int shiftTo, double &outHigh, double &outLow)
{
   if(shiftFrom < shiftTo) { int t = shiftFrom; shiftFrom = shiftTo; shiftTo = t; }
   outHigh = -1.0;
   outLow  = 9999999.0;

   for(int i = shiftTo; i <= shiftFrom; i++)
   {
      double h = iHigh(Symbol(), PERIOD_H1, i);
      double l = iLow(Symbol(), PERIOD_H1, i);
      if(h <= 0 || l <= 0) continue;
      if(h > outHigh) outHigh = h;
      if(l < outLow)  outLow  = l;
   }
   return (outHigh > 0 && outLow < 9999999.0);
}

//======================================================================
//  LEVEL UPDATES (H1 Bars)
//======================================================================
void UpdatePrevDay()
{
   datetime now = TimeCurrent();
   datetime todayStart = now - (now % 86400); // approximate UTC day start
   datetime yestStart  = todayStart - 86400;

   int shiftTodayStart = iBarShift(Symbol(), PERIOD_H1, todayStart, true);
   int shiftYestStart  = iBarShift(Symbol(), PERIOD_H1, yestStart,  true);

   if(shiftTodayStart < 0 || shiftYestStart < 0) return;

   int shiftYestEnd = shiftTodayStart + 1;
   double hi, lo;
   if(HighLowBetween(shiftYestStart, shiftYestEnd, hi, lo))
   {
      g_levels.pdHigh.price = hi; g_levels.pdHigh.isHigh = true;  g_levels.pdHigh.valid = true; g_levels.pdHigh.tag = "PDH";
      g_levels.pdLow.price  = lo; g_levels.pdLow.isHigh  = false; g_levels.pdLow.valid  = true; g_levels.pdLow.tag  = "PDL";
   }
}

void UpdatePrevWeek()
{
   datetime now = TimeCurrent();
   int dayOfWeek = TimeDayOfWeek(now); // 0=Sun, 1=Mon...
   int daysFromMonday = (dayOfWeek == 0) ? 6 : (dayOfWeek - 1);

   datetime todayStart = now - (now % 86400);
   datetime thisWeekStart = todayStart - (daysFromMonday * 86400);
   datetime lastWeekStart = thisWeekStart - (7 * 86400);

   int shiftThisWeek = iBarShift(Symbol(), PERIOD_H1, thisWeekStart, true);
   int shiftLastWeek = iBarShift(Symbol(), PERIOD_H1, lastWeekStart, true);

   if(shiftThisWeek < 0 || shiftLastWeek < 0) return;

   int shiftLastWeekEnd = shiftThisWeek + 1;
   double hi, lo;
   if(HighLowBetween(shiftLastWeek, shiftLastWeekEnd, hi, lo))
   {
      g_levels.pwHigh.price = hi; g_levels.pwHigh.isHigh = true;  g_levels.pwHigh.valid = true; g_levels.pwHigh.tag = "PWH";
      g_levels.pwLow.price  = lo; g_levels.pwLow.isHigh  = false; g_levels.pwLow.valid  = true; g_levels.pwLow.tag  = "PWL";
   }
}

void UpdateOneSession(int startH, int endH, Level &outHigh, Level &outLow, string tag)
{
   datetime now = TimeCurrent();
   int curHour = TimeHour(now);
   datetime todayStart = now - (now % 86400);

   datetime sessStart = todayStart + (startH * 3600);
   datetime sessEnd   = todayStart + (endH * 3600);

   if(now < sessEnd)
   {
      sessStart -= 86400;
      sessEnd   -= 86400;
   }

   int shiftStart = iBarShift(Symbol(), PERIOD_H1, sessStart, true);
   int shiftEnd   = iBarShift(Symbol(), PERIOD_H1, sessEnd,   true);

   if(shiftStart < 0 || shiftEnd < 0) return;

   double hi, lo;
   if(HighLowBetween(shiftStart, shiftEnd, hi, lo))
   {
      outHigh.price = hi; outHigh.isHigh = true;  outHigh.valid = true; outHigh.tag = tag + "H";
      outLow.price  = lo; outLow.isHigh  = false; outLow.valid  = true; outLow.tag  = tag + "L";
   }
}

void UpdateSessions()
{
   UpdateOneSession(InpAsiaStartHour,   InpAsiaEndHour,   g_levels.asiaHigh, g_levels.asiaLow, "ASIA");
   UpdateOneSession(InpLondonStartHour, InpLondonEndHour, g_levels.lonHigh,  g_levels.lonLow,  "LON");
   UpdateOneSession(InpNYStartHour,     InpNYEndHour,     g_levels.nyHigh,   g_levels.nyLow,   "NY");
}

//======================================================================
//  SWINGS (PSH / PSL) on H1
//======================================================================
void UpdateSwings()
{
   int needed = InpSwingLeft + InpSwingRight + 1;
   int total = iBars(Symbol(), PERIOD_H1);
   if(total < needed + 5) return;

   int pivotIdx = InpSwingRight;
   double pivotHi = iHigh(Symbol(), PERIOD_H1, pivotIdx);
   double pivotLo = iLow(Symbol(), PERIOD_H1, pivotIdx);

   bool isSwingHigh = true;
   for(int i = 0; i < needed; i++)
   {
      if(i == pivotIdx) continue;
      if(iHigh(Symbol(), PERIOD_H1, i) >= pivotHi) { isSwingHigh = false; break; }
   }
   if(isSwingHigh)
   {
      g_levels.psHigh.price  = pivotHi;
      g_levels.psHigh.isHigh = true;
      g_levels.psHigh.valid  = true;
      g_levels.psHigh.tag    = "PSH";
   }

   bool isSwingLow = true;
   for(int i = 0; i < needed; i++)
   {
      if(i == pivotIdx) continue;
      if(iLow(Symbol(), PERIOD_H1, i) <= pivotLo) { isSwingLow = false; break; }
   }
   if(isSwingLow)
   {
      g_levels.psLow.price  = pivotLo;
      g_levels.psLow.isHigh = false;
      g_levels.psLow.valid  = true;
      g_levels.psLow.tag    = "PSL";
   }
}

//======================================================================
//  WAVETREND on H1
//======================================================================
double EMA_Step(double price, double prevEMA, int length)
{
   double alpha = 2.0 / (length + 1.0);
   return alpha * price + (1.0 - alpha) * prevEMA;
}

void ComputeWaveTrend(double &wt1_cur, double &wt2_cur, double &wt1_prev, double &wt2_prev)
{
   wt1_cur = 0; wt2_cur = 0; wt1_prev = 0; wt2_prev = 0;
   int n1 = InpWTChannelLen;
   int n2 = InpWTAvgLen;
   int lookback = (n1 + n2) * 3 + 10;
   int total = iBars(Symbol(), PERIOD_H1);
   if(total < lookback) return;

   double hlc3[]; ArrayResize(hlc3, lookback);
   for(int i = 0; i < lookback; i++)
   {
      double h = iHigh(Symbol(), PERIOD_H1, i);
      double l = iLow(Symbol(), PERIOD_H1, i);
      double c = iClose(Symbol(), PERIOD_H1, i);
      hlc3[i] = (h + l + c) / 3.0;
   }

   double esa[]; ArrayResize(esa, lookback);
   esa[lookback - 1] = hlc3[lookback - 1];
   for(int i = lookback - 2; i >= 0; i--)
      esa[i] = EMA_Step(hlc3[i], esa[i + 1], n1);

   double diff[]; ArrayResize(diff, lookback);
   for(int i = 0; i < lookback; i++)
      diff[i] = MathAbs(hlc3[i] - esa[i]);

   double d[]; ArrayResize(d, lookback);
   d[lookback - 1] = diff[lookback - 1];
   for(int i = lookback - 2; i >= 0; i--)
      d[i] = EMA_Step(diff[i], d[i + 1], n1);

   double ci[]; ArrayResize(ci, lookback);
   for(int i = 0; i < lookback; i++)
   {
      double denom = 0.015 * d[i];
      ci[i] = (denom == 0) ? 0 : (hlc3[i] - esa[i]) / denom;
   }

   double wt1[]; ArrayResize(wt1, lookback);
   wt1[lookback - 1] = ci[lookback - 1];
   for(int i = lookback - 2; i >= 0; i--)
      wt1[i] = EMA_Step(ci[i], wt1[i + 1], n2);

   double wt2[]; ArrayResize(wt2, lookback);
   int sig = InpWTSigLen;
   for(int i = 0; i <= 2; i++)
   {
      double sum = 0;
      for(int k = 0; k < sig; k++) sum += wt1[i + k];
      wt2[i] = sum / sig;
   }

   wt1_cur  = wt1[1];
   wt2_cur  = wt2[1];
   wt1_prev = wt1[2];
   wt2_prev = wt2[2];
}

//======================================================================
//  MONEY FLOW on H1
//======================================================================
double g_mf.Compute()
{
   int lookback = InpMFSmooth1 + InpMFSmooth2 + 10;
   int total = iBars(Symbol(), PERIOD_H1);
   if(total < lookback) return 0.0;

   double raw[]; ArrayResize(raw, lookback);
   for(int i = 0; i < lookback; i++)
   {
      double h = iHigh(Symbol(), PERIOD_H1, i);
      double l = iLow(Symbol(), PERIOD_H1, i);
      double c = iClose(Symbol(), PERIOD_H1, i);
      double o = iOpen(Symbol(), PERIOD_H1, i);
      double range = h - l;
      if(range <= 0) { raw[i] = 0; continue; }
      raw[i] = ((c - o) / range) * 100.0 * InpMFCloseWeight;
   }

   double s1[]; ArrayResize(s1, lookback);
   double sum = 0;
   for(int i = lookback - 1; i >= lookback - InpMFSmooth1; i--) sum += raw[i];
   s1[lookback - InpMFSmooth1] = sum / InpMFSmooth1;

   for(int i = lookback - InpMFSmooth1 - 1; i >= 0; i--)
   {
      sum = 0;
      for(int k = 0; k < InpMFSmooth1; k++) sum += raw[i + k];
      s1[i] = sum / InpMFSmooth1;
   }

   double finalVal = 0;
   for(int k = 0; k < InpMFSmooth2; k++) finalVal += s1[1 + k];
   return finalVal / InpMFSmooth2;
}

//======================================================================
//  CONFLUENCE EVALUATION
//======================================================================
double NearestLevelScore(double price, double atr, bool lookForSupport)
{
   Level levels[12];
   int cnt = 0;
   levels[cnt++] = g_levels.pdHigh;   levels[cnt++] = g_levels.pdLow;
   levels[cnt++] = g_levels.pwHigh;   levels[cnt++] = g_levels.pwLow;
   levels[cnt++] = g_levels.asiaHigh; levels[cnt++] = g_levels.asiaLow;
   levels[cnt++] = g_levels.lonHigh;  levels[cnt++] = g_levels.lonLow;
   levels[cnt++] = g_levels.nyHigh;   levels[cnt++] = g_levels.nyLow;
   levels[cnt++] = g_levels.psHigh;   levels[cnt++] = g_levels.psLow;

   double maxProximity = InpLevelProximityATR * atr;
   double bestScore = 0.0;

   for(int i = 0; i < cnt; i++)
   {
      if(!levels[i].valid) continue;
      if(lookForSupport && levels[i].isHigh) continue;
      if(!lookForSupport && !levels[i].isHigh) continue;

      double dist = MathAbs(price - levels[i].price);
      if(dist <= maxProximity)
      {
         double score = (1.0 - (dist / maxProximity)) * InpWeightLevel;
         if(score > bestScore) bestScore = score;
      }
   }
   return bestScore;
}

//======================================================================
//  DYNAMIC TAKE PROFIT (Structural Session Targets)
//======================================================================
double GetDynamicTP(int type, double price, double atr)
{
   double bestTP = 0;
   double minProfitDist = 0.5 * atr;
   double maxTargetDist = 3.5 * atr;

   Level levels[10];
   int cnt = 0;
   levels[cnt++] = g_levels.pdHigh;  levels[cnt++] = g_levels.pdLow;
   levels[cnt++] = g_levels.pwHigh;  levels[cnt++] = g_levels.pwLow;
   levels[cnt++] = g_levels.asiaHigh;levels[cnt++] = g_levels.asiaLow;
   levels[cnt++] = g_levels.lonHigh; levels[cnt++] = g_levels.lonLow;
   levels[cnt++] = g_levels.nyHigh;  levels[cnt++] = g_levels.nyLow;

   if(type == OP_BUY)
   {
      double nearestDist = 999999;
      for(int i = 0; i < cnt; i++)
      {
         if(!levels[i].valid || !levels[i].isHigh) continue;
         double dist = levels[i].price - price;
         if(dist >= minProfitDist && dist <= maxTargetDist && dist < nearestDist)
         {
            nearestDist = dist;
            bestTP = levels[i].price;
         }
      }
      if(g_levels.psHigh.valid && g_levels.psHigh.isHigh)
      {
         double dist = g_levels.psHigh.price - price;
         if(dist >= minProfitDist && dist <= maxTargetDist && dist < nearestDist)
            bestTP = g_levels.psHigh.price;
      }
      if(bestTP <= 0)
         bestTP = price + (InpTP_ATR * atr);
   }
   else // OP_SELL
   {
      double nearestDist = 999999;
      for(int i = 0; i < cnt; i++)
      {
         if(!levels[i].valid || levels[i].isHigh) continue;
         double dist = price - levels[i].price;
         if(dist >= minProfitDist && dist <= maxTargetDist && dist < nearestDist)
         {
            nearestDist = dist;
            bestTP = levels[i].price;
         }
      }
      if(g_levels.psLow.valid && !g_levels.psLow.isHigh)
      {
         double dist = price - g_levels.psLow.price;
         if(dist >= minProfitDist && dist <= maxTargetDist && dist < nearestDist)
            bestTP = g_levels.psLow.price;
      }
      if(bestTP <= 0)
         bestTP = price - (InpTP_ATR * atr);
   }
   return NormalizeDouble(bestTP, Digits);
}

//======================================================================
//  ORDER SIZING & EXECUTION
//======================================================================
double CalcLotSize(double slDistPoints)
{
   double equity = AccountEquity();
   double riskMoney = equity * InpRiskPercent / 100.0;
   double tickValue = MarketInfo(Symbol(), MODE_TICKVALUE);
   double tickSize  = MarketInfo(Symbol(), MODE_TICKSIZE);
   if(tickSize <= 0 || slDistPoints <= 0 || tickValue <= 0) return 0.0;

   double valuePerUnit = (slDistPoints / tickSize) * tickValue;
   if(valuePerUnit <= 0) return 0.0;
   double lots = riskMoney / valuePerUnit;

   double minLot  = MarketInfo(Symbol(), MODE_MINLOT);
   double maxLot  = MarketInfo(Symbol(), MODE_MAXLOT);
   double lotStep = MarketInfo(Symbol(), MODE_LOTSTEP);
   lots = MathFloor(lots / lotStep) * lotStep;
   lots = MathMax(minLot, MathMin(maxLot, lots));
   return lots;
}

void OpenTrade(int type, double atr)
{
   double price = (type == OP_BUY) ? Ask : Bid;
   double slDist = InpSL_ATR * atr;
   double sl = (type == OP_BUY) ? price - slDist : price + slDist;
   double tp = InpDynamicTP ? GetDynamicTP(type, price, atr)
                            : ((type == OP_BUY) ? price + (InpTP_ATR * atr) : price - (InpTP_ATR * atr));

   double lots = CalcLotSize(slDist);
   if(lots <= 0) return;

   int ticket = OrderSend(Symbol(), type, lots, price, 3, sl, tp, InpTradeComment, InpMagic, 0, (type == OP_BUY ? clrGreen : clrRed));
   if(ticket > 0)
      PrintFormat("Order Opened: %s #%d at %.2f | Lots=%.2f | SL=%.2f | TP=%.2f",
         (type == OP_BUY ? "BUY" : "SELL"), ticket, price, lots, sl, tp);
   else
      Print("OrderSend failed with error #", GetLastError());
}

int GetOpenPositionCount(int type)
{
   int count = 0;
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderMagicNumber() != InpMagic) continue;
      if(OrderSymbol() != Symbol()) continue;
      if(OrderType() == type) count++;
   }
   return count;
}

void ClosePositionsByType(int type)
{
   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderMagicNumber() != InpMagic) continue;
      if(OrderSymbol() != Symbol()) continue;
      if(OrderType() == type)
      {
         double closePrice = (type == OP_BUY) ? Bid : Ask;
         PrintFormat("Auto-Close opposite position #%d (%s) on reversal signal", OrderTicket(), (type == OP_BUY ? "BUY" : "SELL"));
         OrderClose(OrderTicket(), OrderLots(), closePrice, 3, clrOrange);
      }
   }
}

//======================================================================
//  PROTECTION: Partial Close 50% & Break-Even Plus Offset (Anti-0.00)
//======================================================================
void ManageBreakEvenAndPartial()
{
   double atr = GetATR();
   if(atr <= 0) return;
   double beTrigger = InpBE_ATR * atr;
   double beOffset  = InpBE_Offset_ATR * atr;

   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderMagicNumber() != InpMagic) continue;
      if(OrderSymbol() != Symbol()) continue;

      int ticket = OrderTicket();
      double openPrice = OrderOpenPrice();
      double curSL = OrderStopLoss();
      double curTP = OrderTakeProfit();
      double lots = OrderLots();
      int type = OrderType();

      if(type == OP_BUY)
      {
         if(Bid - openPrice >= beTrigger)
         {
            // 1. Partial Close 50% if not done yet
            if(InpPartialClose && !HasPartialClosed(ticket))
            {
               double minLot = MarketInfo(Symbol(), MODE_MINLOT);
               double lotStep = MarketInfo(Symbol(), MODE_LOTSTEP);
               double closeLots = MathFloor((lots * InpPartialPercent / 100.0) / lotStep) * lotStep;
               if(closeLots >= minLot && (lots - closeLots) >= minLot)
               {
                  if(OrderClose(ticket, closeLots, Bid, 3, clrGreen))
                  {
                     MarkPartialClosed(ticket);
                     PrintFormat("Partial Close: Closed %.2f lots of BUY #%d | Locked profit to cash!", closeLots, ticket);
                     // Re-select remaining order
                     OrderSelect(ticket, SELECT_BY_TICKET);
                  }
               }
            }

            // 2. Move SL to Entry + Offset (Guarantees positive exit instead of 0.00!)
            double newSL = NormalizeDouble(openPrice + beOffset, Digits);
            if(curSL < newSL)
            {
               if(OrderModify(ticket, openPrice, newSL, curTP, 0, clrBlue))
                  PrintFormat("Break-Even+ moved for BUY #%d: NewSL=%.2f (+%.2f profit locked)", ticket, newSL, beOffset);
            }
         }
      }
      else if(type == OP_SELL)
      {
         if(openPrice - Ask >= beTrigger)
         {
            // 1. Partial Close 50%
            if(InpPartialClose && !HasPartialClosed(ticket))
            {
               double minLot = MarketInfo(Symbol(), MODE_MINLOT);
               double lotStep = MarketInfo(Symbol(), MODE_LOTSTEP);
               double closeLots = MathFloor((lots * InpPartialPercent / 100.0) / lotStep) * lotStep;
               if(closeLots >= minLot && (lots - closeLots) >= minLot)
               {
                  if(OrderClose(ticket, closeLots, Ask, 3, clrRed))
                  {
                     MarkPartialClosed(ticket);
                     PrintFormat("Partial Close: Closed %.2f lots of SELL #%d | Locked profit to cash!", closeLots, ticket);
                     OrderSelect(ticket, SELECT_BY_TICKET);
                  }
               }
            }

            // 2. Move SL to Entry - Offset
            double newSL = NormalizeDouble(openPrice - beOffset, Digits);
            if(curSL == 0 || curSL > newSL)
            {
               if(OrderModify(ticket, openPrice, newSL, curTP, 0, clrBlue))
                  PrintFormat("Break-Even+ moved for SELL #%d: NewSL=%.2f (+%.2f profit locked)", ticket, newSL, beOffset);
            }
         }
      }
   }
}

//======================================================================
//  PROTECTION: Trailing Stop
//======================================================================
void ManageTrailing()
{
   if(!InpUseTrailing) return;
   double atr = GetATR();
   if(atr <= 0) return;

   double trailStart = InpTrailStart_ATR * atr;
   double trailDist  = InpTrailDistance_ATR * atr;
   double trailStep  = InpTrailStep_ATR * atr;

   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderMagicNumber() != InpMagic) continue;
      if(OrderSymbol() != Symbol()) continue;

      int ticket = OrderTicket();
      double openPrice = OrderOpenPrice();
      double curSL = OrderStopLoss();
      double curTP = OrderTakeProfit();
      int type = OrderType();

      if(type == OP_BUY)
      {
         if(Bid - openPrice >= trailStart)
         {
            double newSL = NormalizeDouble(Bid - trailDist, Digits);
            if(newSL > curSL + trailStep)
               OrderModify(ticket, openPrice, newSL, curTP, 0, clrBlue);
         }
      }
      else if(type == OP_SELL)
      {
         if(openPrice - Ask >= trailStart)
         {
            double newSL = NormalizeDouble(Ask + trailDist, Digits);
            if(curSL == 0 || newSL < curSL - trailStep)
               OrderModify(ticket, openPrice, newSL, curTP, 0, clrBlue);
         }
      }
   }
}

//======================================================================
//  PROTECTION: Early Cut Loss on Indicator Reversal (Anti-Full SL)
//======================================================================
void ManageIndicatorExit()
{
   if(!InpIndicatorExit) return;
   double atr = GetATR();
   if(atr <= 0) return;

   double wt1_cur, wt2_cur, wt1_prev, wt2_prev;
   g_wt.Compute(wt1_cur, wt2_cur, wt1_prev, wt2_prev);
   bool crossUp = (wt1_prev <= wt2_prev) && (wt1_cur > wt2_cur);
   bool crossDn = (wt1_prev >= wt2_prev) && (wt1_cur < wt2_cur);
   double mf = g_mf.Compute();

   for(int i = OrdersTotal() - 1; i >= 0; i--)
   {
      if(!OrderSelect(i, SELECT_BY_POS, MODE_TRADES)) continue;
      if(OrderMagicNumber() != InpMagic) continue;
      if(OrderSymbol() != Symbol()) continue;

      int ticket = OrderTicket();
      double openPrice = OrderOpenPrice();
      double lots = OrderLots();
      int type = OrderType();

      if(type == OP_BUY)
      {
         // If price moved in profit and starts hooking down, OR if floating in loss and signs clearly reversed
         if((wt1_cur >= InpWTExtreme && (crossDn || wt1_cur < wt2_cur)) || (mf < -15.0 && crossDn))
         {
            PrintFormat("Early Cut Loss / Profit Lock Exit: Closing BUY #%d (Bid=%.2f, Open=%.2f, WT=%.2f, MF=%.2f)",
               ticket, Bid, openPrice, wt1_cur, mf);
            OrderClose(ticket, lots, Bid, 3, clrMagenta);
         }
      }
      else if(type == OP_SELL)
      {
         if((wt1_cur <= -InpWTExtreme && (crossUp || wt1_cur > wt2_cur)) || (mf > 15.0 && crossUp))
         {
            PrintFormat("Early Cut Loss / Profit Lock Exit: Closing SELL #%d (Ask=%.2f, Open=%.2f, WT=%.2f, MF=%.2f)",
               ticket, Ask, openPrice, wt1_cur, mf);
            OrderClose(ticket, lots, Ask, 3, clrMagenta);
         }
      }
   }
}

//======================================================================
//  NEW BAR EVALUATION
//======================================================================
void CheckNewBarAndTrade()
{

   if(g_license != NULL && !g_license.CanTrade()) {
      Comment("License invalid or expired. Trading halted.");
      return;
   }

   datetime curBarTime = iTime(Symbol(), PERIOD_H1, 0);
   if(curBarTime == lastBarTime) return;
   lastBarTime = curBarTime;

   g_levels.UpdatePrevDay();
   g_levels.UpdatePrevWeek();
   g_levels.UpdateSessions();
   g_levels.UpdateSwings();

   double atr = GetATR();
   if(atr <= 0) return;

   double wt1_cur, wt2_cur, wt1_prev, wt2_prev;
   g_wt.Compute(wt1_cur, wt2_cur, wt1_prev, wt2_prev);
   bool crossUp = (wt1_prev <= wt2_prev) && (wt1_cur > wt2_cur);
   bool crossDn = (wt1_prev >= wt2_prev) && (wt1_cur < wt2_cur);

   double mf = g_mf.Compute();
   double price = iClose(Symbol(), PERIOD_H1, 1);

   double bullScore = 0, bearScore = 0;
   if(crossUp) bullScore += InpWeightWaveTrend;
   if(crossDn) bearScore += InpWeightWaveTrend;
   if(mf > 0)  bullScore += InpWeightMoneyFlow;
   if(mf < 0)  bearScore += InpWeightMoneyFlow;

   bullScore += NearestLevelScore(price, atr, true);
   bearScore += NearestLevelScore(price, atr, false);

   Comment(StringFormat(
      "[LIQUIDITY TRACKER v3 - H1 MT4]\nPDH=%.2f PDL=%.2f | PWH=%.2f PWL=%.2f\nASIAH=%.2f ASIAL=%.2f | LONH=%.2f LONL=%.2f | NYH=%.2f NYL=%.2f\nPSH=%.2f PSL=%.2f\nWT1=%.2f WT2=%.2f MF=%.2f\nBullScore=%.2f BearScore=%.2f (Min=%.2f)",
      g_levels.pdHigh.price, g_levels.pdLow.price, g_levels.pwHigh.price, g_levels.pwLow.price,
      g_levels.asiaHigh.price, g_levels.asiaLow.price, g_levels.lonHigh.price, g_levels.lonLow.price, g_levels.nyHigh.price, g_levels.nyLow.price,
      g_levels.psHigh.price, g_levels.psLow.price, wt1_cur, wt2_cur, mf, bullScore, bearScore, InpMinConfluenceScore));

   if(bullScore >= InpMinConfluenceScore)
   {
      if(InpCloseOpposite) ClosePositionsByType(OP_SELL);
      if(!InpOneTradeAtATime || GetOpenPositionCount(OP_BUY) == 0)
         OpenTrade(OP_BUY, atr);
   }
   else if(bearScore >= InpMinConfluenceScore)
   {
      if(InpCloseOpposite) ClosePositionsByType(OP_BUY);
      if(!InpOneTradeAtATime || GetOpenPositionCount(OP_SELL) == 0)
         OpenTrade(OP_SELL, atr);
   }
}

//======================================================================
//  ON TICK (Runs on every price change)
//======================================================================
void OnTick()
{
   ManageBreakEvenAndPartial();
   ManageTrailing();
   ManageIndicatorExit();
   CheckNewBarAndTrade();
}

void OnTimer() {
   if(g_license != NULL) g_license.Validate();
}
