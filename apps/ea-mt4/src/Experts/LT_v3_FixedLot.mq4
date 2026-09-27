//+------------------------------------------------------------------+
//|                                Liquidity_Tracker_v3_FixedLot.mq4 |
//| Dedicated H1 Swing EA: Fixed Lot + Stepped Trailing to Full TP   |
//| Multi-level SMC: WaveTrend + Money Flow + Liquidity Levels       |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property link      "https://github.com/Fiyanz/quant-ea-platform"
#property version   "3.30"
// Version reported to the license API. Must match #property version above,
// otherwise min_version enforcement and per-release statistics are wrong.
#define EA_VERSION    "3.30"
#property description "Dedicated H1 Swing EA (MetaTrader 4) with Fixed Lot & Stepped Trailing"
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


enum ENUM_VALBURY_TIME_MODE
{
   VALBURY_AUTO_DST     = 0, // Auto-Detect (GMT+3 EEST Summer / GMT+2 EET Winter)
   VALBURY_FORCE_EEST_3 = 1, // Paksa GMT+3 (EEST Summer - Maret s/d Oktober)
   VALBURY_FORCE_EET_2  = 2  // Paksa GMT+2 (EET Winter - November s/d Maret)
};

//======================================================================
//  INPUT PARAMETERS
//======================================================================
input string  InpTradeComment       = "LT v3 FixedLot MT4";
input double  InpMinConfluenceScore = 0.30;    // Minimum total score to enter
input int     InpATRPeriod          = 14;      // ATR Period
input double  InpSL_ATR             = 1.5;     // SL = x * ATR
input double  InpTP_ATR             = 4.5;     // Fallback TP = x * ATR (Target pola reward penuh ~$200)
input bool    InpDynamicTP          = true;    // Target nearest liquidity pool instead of fixed ATR
input bool    InpCloseOpposite      = false;   // Let trade run to TP/SL without auto-flip
input bool    InpIndicatorExit      = false;   // Let trade run to TP/SL without early indicator cut

input string  InpSecMoney           = "--- Money Management (Fixed Lot) ---";
input double  InpLotSize            = 0.05;    // Ukuran Lot Tetap per Transaksi (misal: 0.01, 0.02, 0.05)
input int     InpMagic              = 20260926;// Magic Number Khusus Fixed Lot MT4
input bool    InpOneTradeAtATime    = true;    // Allow only one trade at a time

input string  InpSecRisk            = "--- Profit Locking & Protection ---";
input double  InpBE_ATR             = 1.0;     // Floating profit >= x*ATR to trigger Break-Even
input double  InpBE_Offset_ATR      = 0.0;     // Move SL to Entry (0.0 = exact entry price)

input string  InpSecTrail           = "--- Stepped Trailing Stop ---";
input bool    InpUseTrailing        = true;    // Enable Stepped Trailing Stop
input double  InpTrailStart_ATR     = 1.2;     // Start trailing after profit >= x*ATR
input double  InpTrailDistance_ATR  = 1.0;     // Distance behind current price (x*ATR ~20 pts Gold breathing room)
input double  InpTrailStep_ATR      = 0.2;     // Minimum improvement before SL is modified again

input string                 InpSecValbury       = "--- Valbury Server Time Settings (EET/EEST) ---";
input ENUM_VALBURY_TIME_MODE InpValburyTimeMode  = VALBURY_AUTO_DST; // Mode Penyesuaian Jam Server Valbury (Auto EET/EEST)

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

   Print("=== Liquidity Tracker v3 FixedLot MT4 Initialized on ", Symbol(), " ===");
   Print("Magic: ", InpMagic, " | Fixed Lot: ", InpLotSize, " | Mode: ", EnumToString(InpValburyTimeMode));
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
//  VALBURY TIMEZONE ENGINE (Adaptive EET / EEST)
//======================================================================
int GetValburyOffset()
{
   if(InpValburyTimeMode == VALBURY_FORCE_EEST_3) return 3;
   if(InpValburyTimeMode == VALBURY_FORCE_EET_2)  return 2;

   // 1. Deteksi dinamis selisih Jam Server MT4 vs Jam GMT
   datetime srv = TimeCurrent();
   datetime gmt = TimeGMT();
   if(srv > 0 && gmt > 0)
   {
      double diffHours = (double)(srv - gmt) / 3600.0;
      int diff = (int)MathRound(diffHours);
      if(diff == 2 || diff == 3) return diff;
   }

   // 2. Fallback Kalender DST Eropa/AS (Musim Panas Maret s/d Oktober = GMT+3)
   MqlDateTime dt;
   TimeToStruct(srv > 0 ? srv : TimeLocal(), dt);
   if(dt.mon >= 4 && dt.mon <= 9) return 3;   // April - September pasti Summer (GMT+3)
   if(dt.mon == 3 && dt.day >= 15) return 3;  // Pertengahan ke akhir Maret
   if(dt.mon == 10 && dt.day <= 25) return 3; // Awal - pertengahan Oktober

   return 2; // Musim Dingin (GMT+2)
}

string GetValburyZoneName(int offset)
{
   if(offset == 3) return "EEST (GMT+3 Summer / DST)";
   return "EET (GMT+2 Winter)";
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
   datetime todayStart = now - (now % 86400);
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
   int dayOfWeek = TimeDayOfWeek(now);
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

bool SessionHighLow(int startHour, int endHour, double &outHigh, double &outLow)
{
   datetime now = TimeCurrent();
   datetime dayStart = now - (now % 86400);

   datetime sessStart = dayStart + startHour * 3600;
   datetime sessEnd;
   if(endHour > startHour)
      sessEnd = dayStart + endHour * 3600;
   else
      sessEnd = dayStart + 86400 + endHour * 3600;

   if(sessEnd > now)
   {
      sessStart -= 86400;
      sessEnd   -= 86400;
   }

   int shiftStart = iBarShift(Symbol(), PERIOD_H1, sessStart, true);
   int shiftEnd   = iBarShift(Symbol(), PERIOD_H1, sessEnd,   true);
   if(shiftStart < 0 || shiftEnd < 0) return false;

   return HighLowBetween(shiftStart, shiftEnd, outHigh, outLow);
}

void UpdateSessions()
{
   int offset = GetValburyOffset();

   // Sesi referensi standar UTC:
   // Asia: 00:00 - 06:00 UTC
   // London: 07:00 - 15:00 UTC
   // New York: 12:00 - 20:00 UTC
   int asiaStart = (0  + offset + 24) % 24;
   int asiaEnd   = (6  + offset + 24) % 24;
   int lonStart  = (7  + offset + 24) % 24;
   int lonEnd    = (15 + offset + 24) % 24;
   int nyStart   = (12 + offset + 24) % 24;
   int nyEnd     = (20 + offset + 24) % 24;

   double hi, lo;
   if(SessionHighLow(asiaStart, asiaEnd, hi, lo))
   {
      g_levels.asiaHigh.price = hi; g_levels.asiaHigh.isHigh = true;  g_levels.asiaHigh.valid = true; g_levels.asiaHigh.tag = "ASIAH";
      g_levels.asiaLow.price  = lo; g_levels.asiaLow.isHigh  = false; g_levels.asiaLow.valid  = true; g_levels.asiaLow.tag  = "ASIAL";
   }
   if(SessionHighLow(lonStart, lonEnd, hi, lo))
   {
      g_levels.lonHigh.price = hi; g_levels.lonHigh.isHigh = true;  g_levels.lonHigh.valid = true; g_levels.lonHigh.tag = "LONH";
      g_levels.lonLow.price  = lo; g_levels.lonLow.isHigh  = false; g_levels.lonLow.valid  = true; g_levels.lonLow.tag  = "LONL";
   }
   if(SessionHighLow(nyStart, nyEnd, hi, lo))
   {
      g_levels.nyHigh.price = hi; g_levels.nyHigh.isHigh = true;  g_levels.nyHigh.valid = true; g_levels.nyHigh.tag = "NYH";
      g_levels.nyLow.price  = lo; g_levels.nyLow.isHigh  = false; g_levels.nyLow.valid  = true; g_levels.nyLow.tag  = "NYL";
   }
}

void UpdateSwings()
{
   int total = iBars(Symbol(), PERIOD_H1);
   int maxScan = MathMin(total - InpSwingLeft - InpSwingRight - 1, 1000);
   if(maxScan <= 0) return;

   bool foundHigh = false, foundLow = false;
   for(int shift = InpSwingRight; shift < maxScan && !(foundHigh && foundLow); shift++)
   {
      if(!foundHigh)
      {
         bool isPivotHigh = true;
         double curH = iHigh(Symbol(), PERIOD_H1, shift);
         for(int k = 1; k <= InpSwingLeft && isPivotHigh; k++)
            if(iHigh(Symbol(), PERIOD_H1, shift + k) >= curH) isPivotHigh = false;
         for(int k = 1; k <= InpSwingRight && isPivotHigh; k++)
            if(iHigh(Symbol(), PERIOD_H1, shift - k) >= curH) isPivotHigh = false;
         if(isPivotHigh)
         {
            g_levels.psHigh.price = curH; g_levels.psHigh.isHigh = true; g_levels.psHigh.valid = true; g_levels.psHigh.tag = "PSH";
            foundHigh = true;
         }
      }
      if(!foundLow)
      {
         bool isPivotLow = true;
         double curL = iLow(Symbol(), PERIOD_H1, shift);
         for(int k = 1; k <= InpSwingLeft && isPivotLow; k++)
            if(iLow(Symbol(), PERIOD_H1, shift + k) <= curL) isPivotLow = false;
         for(int k = 1; k <= InpSwingRight && isPivotLow; k++)
            if(iLow(Symbol(), PERIOD_H1, shift - k) <= curL) isPivotLow = false;
         if(isPivotLow)
         {
            g_levels.psLow.price = curL; g_levels.psLow.isHigh = false; g_levels.psLow.valid = true; g_levels.psLow.tag = "PSL";
            foundLow = true;
         }
      }
   }
}

//======================================================================
//  WAVETREND
//======================================================================
void ComputeWaveTrend(double &wt1_cur, double &wt2_cur, double &wt1_prev, double &wt2_prev)
{
   int lookback = 300;
   double hlc3[]; ArrayResize(hlc3, lookback);
   for(int i = 0; i < lookback; i++)
   {
      double h = iHigh(Symbol(), PERIOD_H1, lookback - 1 - i);
      double l = iLow(Symbol(),  PERIOD_H1, lookback - 1 - i);
      double c = iClose(Symbol(), PERIOD_H1, lookback - 1 - i);
      hlc3[i] = (h + l + c) / 3.0;
   }

   double alphaChan = 2.0 / (InpWTChannelLen + 1.0);
   double alphaAvg  = 2.0 / (InpWTAvgLen + 1.0);

   double esa[], dev[], ci[], wt1[], wt2[];
   ArrayResize(esa, lookback); ArrayResize(dev, lookback); ArrayResize(ci, lookback);
   ArrayResize(wt1, lookback); ArrayResize(wt2, lookback);

   esa[0] = hlc3[0];
   dev[0] = 0;
   ci[0]  = 0;
   wt1[0] = 0;

   for(int i = 1; i < lookback; i++)
   {
      esa[i] = alphaChan * hlc3[i] + (1.0 - alphaChan) * esa[i - 1];
      double absDev = MathAbs(hlc3[i] - esa[i]);
      dev[i] = alphaChan * absDev + (1.0 - alphaChan) * dev[i - 1];
      ci[i]  = (dev[i] != 0) ? (hlc3[i] - esa[i]) / (0.015 * dev[i]) : 0.0;
      wt1[i] = alphaAvg * ci[i] + (1.0 - alphaAvg) * wt1[i - 1];
   }

   for(int i = 0; i < lookback; i++)
   {
      if(i < InpWTSigLen - 1) { wt2[i] = wt1[i]; continue; }
      double sum = 0;
      for(int k = 0; k < InpWTSigLen; k++) sum += wt1[i - k];
      wt2[i] = sum / InpWTSigLen;
   }

   wt1_cur  = wt1[lookback - 1];
   wt2_cur  = wt2[lookback - 1];
   wt1_prev = wt1[lookback - 2];
   wt2_prev = wt2[lookback - 2];
}

//======================================================================
//  MONEY FLOW
//======================================================================
double SmoothSeries(double &src[], int len, int n)
{
   double alpha = 2.0 / (len + 1.0);
   double out = src[0];
   for(int i = 1; i < n; i++) out = alpha * src[i] + (1.0 - alpha) * out;
   return out;
}

double g_mf.Compute()
{
   int lookback = 100;
   double raw[]; ArrayResize(raw, lookback);
   for(int i = 0; i < lookback; i++)
   {
      int shift = lookback - 1 - i;
      double o = iOpen(Symbol(), PERIOD_H1, shift);
      double h = iHigh(Symbol(), PERIOD_H1, shift);
      double l = iLow(Symbol(), PERIOD_H1, shift);
      double c = iClose(Symbol(), PERIOD_H1, shift);
      double rng = h - l;
      double bodyPos   = (rng > 0) ? (c - o) / rng : 0.0;
      double deltaMult = (rng > 0) ? ((c - l) - (h - c)) / rng : 0.0;
      raw[i] = bodyPos * (1.0 - InpMFCloseWeight) + deltaMult * InpMFCloseWeight;
   }

   double alpha1 = 2.0 / (InpMFSmooth1 + 1.0);
   double alpha2 = 2.0 / (MathMax(InpMFSmooth2, 2) + 1.0);
   double e1 = raw[0], e2 = raw[0];
   for(int i = 1; i < lookback; i++)
   {
      e1 = alpha1 * raw[i] + (1.0 - alpha1) * e1;
      e2 = alpha2 * e1     + (1.0 - alpha2) * e2;
   }
   return (InpMFSmooth2 <= 1) ? e1 : e2;
}

//======================================================================
//  CONFLUENCE SCORING
//======================================================================
double NearestLevelScore(double price, double atr, bool wantLow)
{
   double bestDist = -1;
   Level levels[10];
   int cnt = 0;
   levels[cnt++] = g_levels.pdHigh;  levels[cnt++] = g_levels.pdLow;
   levels[cnt++] = g_levels.pwHigh;  levels[cnt++] = g_levels.pwLow;
   levels[cnt++] = g_levels.asiaHigh;levels[cnt++] = g_levels.asiaLow;
   levels[cnt++] = g_levels.lonHigh; levels[cnt++] = g_levels.lonLow;
   levels[cnt++] = g_levels.nyHigh;  levels[cnt++] = g_levels.nyLow;

   for(int i = 0; i < cnt; i++)
   {
      if(!levels[i].valid) continue;
      if(levels[i].isHigh == wantLow) continue;
      double d = MathAbs(price - levels[i].price);
      if(bestDist < 0 || d < bestDist) bestDist = d;
   }
   if(g_levels.psHigh.valid && g_levels.psHigh.isHigh == !wantLow) { double d = MathAbs(price - g_levels.psHigh.price); if(bestDist < 0 || d < bestDist) bestDist = d; }
   if(g_levels.psLow.valid  && g_levels.psLow.isHigh  == !wantLow) { double d = MathAbs(price - g_levels.psLow.price);  if(bestDist < 0 || d < bestDist) bestDist = d; }

   if(bestDist < 0) return 0.0;
   double tolerance = InpLevelProximityATR * atr;
   if(bestDist <= tolerance) return InpWeightLevel;
   return 0.0;
}

//======================================================================
//  DYNAMIC STRUCTURAL TAKE PROFIT
//======================================================================
double GetDynamicTP(int type, double price, double atr)
{
   double bestTP = 0;
   double minProfitDist = 2.0 * atr;
   double maxTargetDist = 5.0 * atr;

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
   else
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
//  ORDER SIZING (Fixed Lot)
//======================================================================
double CalcLotSize()
{
   double minLot  = MarketInfo(Symbol(), MODE_MINLOT);
   double maxLot  = MarketInfo(Symbol(), MODE_MAXLOT);
   double lotStep = MarketInfo(Symbol(), MODE_LOTSTEP);
   double lots    = MathFloor(InpLotSize / lotStep) * lotStep;
   return MathMax(minLot, MathMin(maxLot, lots));
}

void OpenTrade(int type, double atr)
{
   double price = (type == OP_BUY) ? Ask : Bid;
   double slDist = InpSL_ATR * atr;
   double sl = (type == OP_BUY) ? price - slDist : price + slDist;
   double tp = InpDynamicTP ? GetDynamicTP(type, price, atr)
                            : ((type == OP_BUY) ? price + (InpTP_ATR * atr) : price - (InpTP_ATR * atr));

   double lots = CalcLotSize();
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
         OrderClose(OrderTicket(), OrderLots(), closePrice, 3, clrOrange);
      }
   }
}

//======================================================================
//  PROTECTION: Break-Even
//======================================================================
void ManageBreakEven()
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
      int type = OrderType();

      if(type == OP_BUY)
      {
         if(Bid - openPrice >= beTrigger)
         {
            double newSL = NormalizeDouble(openPrice + beOffset, Digits);
            if(curSL < newSL)
            {
               if(OrderModify(ticket, openPrice, newSL, curTP, 0, clrBlue))
                  PrintFormat("Break-Even moved for BUY #%d: NewSL=%.2f", ticket, newSL);
            }
         }
      }
      else if(type == OP_SELL)
      {
         if(openPrice - Ask >= beTrigger)
         {
            double newSL = NormalizeDouble(openPrice - beOffset, Digits);
            if(curSL == 0 || curSL > newSL)
            {
               if(OrderModify(ticket, openPrice, newSL, curTP, 0, clrBlue))
                  PrintFormat("Break-Even moved for SELL #%d: NewSL=%.2f", ticket, newSL);
            }
         }
      }
   }
}

//======================================================================
//  PROTECTION: Stepped Trailing Stop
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

   int offset = GetValburyOffset();
   string zoneName = GetValburyZoneName(offset);

   int asiaStart = (0  + offset + 24) % 24;
   int asiaEnd   = (6  + offset + 24) % 24;
   int lonStart  = (7  + offset + 24) % 24;
   int lonEnd    = (15 + offset + 24) % 24;
   int nyStart   = (12 + offset + 24) % 24;
   int nyEnd     = (20 + offset + 24) % 24;

   Comment(StringFormat(
      "[LIQUIDITY TRACKER v3 - FIXED LOT H1 MT4]\n" +
      "Server Zone: %s (Offset: %+d)\n" +
      "Sessions: Asia: %02d-%02d | London: %02d-%02d | NewYork: %02d-%02d\n" +
      "Fixed Lot: %.2f | Magic: %d\n" +
      "PDH=%.2f PDL=%.2f | PWH=%.2f PWL=%.2f\n" +
      "ASIAH=%.2f ASIAL=%.2f | LONH=%.2f LONL=%.2f | NYH=%.2f NYL=%.2f\n" +
      "PSH=%.2f PSL=%.2f\n" +
      "WT1=%.2f WT2=%.2f | MF=%.2f | ATR=%.2f\n" +
      "BullScore=%.2f BearScore=%.2f (Need: %.2f)",
      zoneName, offset,
      asiaStart, asiaEnd, lonStart, lonEnd, nyStart, nyEnd,
      InpLotSize, InpMagic,
      g_levels.pdHigh.price, g_levels.pdLow.price, g_levels.pwHigh.price, g_levels.pwLow.price,
      g_levels.asiaHigh.price, g_levels.asiaLow.price, g_levels.lonHigh.price, g_levels.lonLow.price, g_levels.nyHigh.price, g_levels.nyLow.price,
      g_levels.psHigh.price, g_levels.psLow.price,
      wt1_cur, wt2_cur, mf, atr,
      bullScore, bearScore, InpMinConfluenceScore));

   if(InpOneTradeAtATime && GetOpenPositionCount(OP_BUY) + GetOpenPositionCount(OP_SELL) > 0) return;

   if(bullScore >= InpMinConfluenceScore)
   {
      if(InpCloseOpposite) ClosePositionsByType(OP_SELL);
      OpenTrade(OP_BUY, atr);
   }
   else if(bearScore >= InpMinConfluenceScore)
   {
      if(InpCloseOpposite) ClosePositionsByType(OP_BUY);
      OpenTrade(OP_SELL, atr);
   }
}

//======================================================================
//  ON TICK
//======================================================================
void OnTick()
{
   ManageBreakEven();
   ManageTrailing();
   CheckNewBarAndTrade();
}

void OnTimer() {
   if(g_license != NULL) g_license.Validate();
}
