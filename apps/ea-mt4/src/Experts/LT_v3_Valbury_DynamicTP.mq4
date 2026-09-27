//+------------------------------------------------------------------+
//|                      Liquidity_Tracker_v3_Valbury_DynamicTP.mq4  |
//| Dedicated Valbury Asia Futures H1 Swing EA                       |
//| Target Take Profit: Dynamic SMC Structural Liquidity Pools       |
//| Auto-Adaptive EET (GMT+2) / EEST (GMT+3 DST) Timezone Engine     |
//| Stepped Trailing Stop Protection (+30, +40, Naik Tiap 10 Poin)   |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property link      "https://github.com/Fiyanz/quant-ea-platform"
#property version   "3.50"
// Version reported to the license API. Must match #property version above,
// otherwise min_version enforcement and per-release statistics are wrong.
#define EA_VERSION    "3.50"
#property description "Dedicated Valbury H1 EA with Dynamic Liquidity Pool TP & Adaptive EET/EEST Timezone"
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
input string                 InpSecValbury       = "=== Valbury Asia Futures Time Settings ===";
input ENUM_VALBURY_TIME_MODE InpValburyTimeMode  = VALBURY_AUTO_DST; // Mode Penyesuaian Jam Server Valbury

input string                 InpSecMoney         = "=== Money Management (Automatic Lot) ===";
input double                 InpRiskPercent      = 0.25;     // % Equity diresikokan per trade (Otomatis hitung Lot, misal ~$25 pada $10k)
input int                    InpMagic            = 20260929; // Magic Number Khusus Valbury Dynamic TP MT4
input bool                   InpOneTradeAtATime  = true;     // Hanya 1 transaksi terbuka sekaligus

input string                 InpSecTargets       = "=== Dynamic Liquidity Take Profit (SMC) ===";
input bool                   InpDynamicTP        = true;     // Targetkan Level Likuiditas Nyata (PDH/PDL, PWH/PWL, ASIA, LON, NY, Swings)
input double                 InpMinRR            = 1.5;      // Rasio Risk:Reward Minimal ke Pool Likuiditas (1.5x SL)
input double                 InpSL_Points        = 20.0;     // Stop Loss Awal = 20 Poin
input double                 InpFallbackTP_Pts   = 50.0;     // Fallback TP jika tidak ada pool likuiditas terdekat (50 Poin)
input int                    InpATRPeriod        = 14;       // Periode ATR
input bool                   InpCloseOpposite    = false;    // Biarkan transaksi berjalan ke TP/SL tanpa auto-flip
input bool                   InpIndicatorExit    = false;    // Biarkan transaksi berjalan ke TP/SL tanpa cut awal

input string                 InpSecProtection    = "=== Stepped Trailing Stop (Tangga +30, +40 Tiap 10 Poin) ===";
input bool                   InpUseSteppedTrail  = true;     // Aktifkan Tangga Trailing Stop Bertahap
input double                 InpBE_Trigger_Pts   = 20.0;     // Tahap 0: Profit >= +20 Poin -> Geser SL ke Entry (+0 BE)
input double                 InpStep1_Trigger    = 30.0;     // Tahap 1: Profit >= +30 Poin -> Kunci SL di +10 Poin
input double                 InpStep1_Lock       = 10.0;     // Nilai profit yang dikunci di Tahap 1 (+10)
input double                 InpStep2_Trigger    = 40.0;     // Tahap 2: Profit >= +40 Poin -> Kunci SL di +20 Poin
input double                 InpStep2_Lock       = 20.0;     // Nilai profit yang dikunci di Tahap 2 (+20)
input double                 InpStepInc_Pts      = 10.0;     // Kenaikan bertahap berikutnya (tiap 10 poin)

input string                 InpSecSwings        = "=== H1 Major Swings (PSH/PSL) ===";
input int                    InpSwingLeft        = 30;       // Bars left for pivot (30 hours lookback)
input int                    InpSwingRight       = 3;        // Bars right for pivot

input string                 InpSecWaveTrend     = "=== WaveTrend Oscillator ===";
input int                    InpWTChannelLen     = 9;        // Channel length
input int                    InpWTAvgLen         = 12;       // Average length
input int                    InpWTSigLen         = 3;        // Signal length
input double                 InpWTExtreme        = 60.0;     // Extreme level (+60/-60)

input string                 InpSecMoneyFlow     = "=== Money Flow ===";
input int                    InpMFSmooth1        = 21;       // Flow smooth 1
input int                    InpMFSmooth2        = 9;        // Flow smooth 2
input double                 InpMFCloseWeight    = 0.5;

input string                 InpSecConfluence    = "=== Confluence Weights ===";
input double                 InpWeightWaveTrend  = 0.30;
input double                 InpWeightMoneyFlow  = 0.25;
input double                 InpWeightLevel      = 0.45;
input double                 InpLevelProximityATR= 1.2;      // Seberapa dekat harga ke level (x ATR)
input double                 InpMinConfluenceScore= 0.30;    // Minimum total score untuk entri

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

   Print("=== Liquidity Tracker v3 Valbury DynamicTP Initialized on ", Symbol(), " ===");
   Print("Magic: ", InpMagic, " | Risk: ", InpRiskPercent, "% | Dynamic Liquidity TP: ", (InpDynamicTP ? "Active" : "Fixed"));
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
      if(h > outHigh) outHigh = h;
      if(l < outLow)  outLow  = l;
   }

   return (outHigh > 0 && outLow < 9999998.0);
}

//======================================================================
//  STRUCTURAL LEVEL CALCULATIONS (Liquidity Pools)
//======================================================================
void UpdatePrevDay()
{
   datetime now = TimeCurrent();
   MqlDateTime dtNow;
   TimeToStruct(now, dtNow);
   dtNow.hour = 0; dtNow.min = 0; dtNow.sec = 0;
   datetime todayStart = StructToTime(dtNow);
   datetime yestStart  = todayStart - 86400;

   int shiftToday = iBarShift(Symbol(), PERIOD_H1, todayStart, true);
   int shiftYest  = iBarShift(Symbol(), PERIOD_H1, yestStart,  true);
   if(shiftToday < 0 || shiftYest < 0) return;

   double hi, lo;
   if(HighLowBetween(shiftYest, shiftToday + 1, hi, lo))
   {
      g_levels.pdHigh.price = hi; g_levels.pdHigh.isHigh = true;  g_levels.pdHigh.valid = true; g_levels.pdHigh.tag = "PDH";
      g_levels.pdLow.price  = lo; g_levels.pdLow.isHigh  = false; g_levels.pdLow.valid  = true; g_levels.pdLow.tag  = "PDL";
   }
}

void UpdatePrevWeek()
{
   datetime now = TimeCurrent();
   MqlDateTime dtNow;
   TimeToStruct(now, dtNow);
   int daysSinceMonday = (dtNow.day_of_week == 0) ? 6 : (dtNow.day_of_week - 1);
   dtNow.hour = 0; dtNow.min = 0; dtNow.sec = 0;
   datetime thisWeekStart = StructToTime(dtNow) - (daysSinceMonday * 86400);
   datetime lastWeekStart = thisWeekStart - (7 * 86400);

   int shiftThisWeek = iBarShift(Symbol(), PERIOD_H1, thisWeekStart, true);
   int shiftLastWeek = iBarShift(Symbol(), PERIOD_H1, lastWeekStart, true);
   if(shiftThisWeek < 0 || shiftLastWeek < 0) return;

   double hi, lo;
   if(HighLowBetween(shiftLastWeek, shiftThisWeek + 1, hi, lo))
   {
      g_levels.pwHigh.price = hi; g_levels.pwHigh.isHigh = true;  g_levels.pwHigh.valid = true; g_levels.pwHigh.tag = "PWH";
      g_levels.pwLow.price  = lo; g_levels.pwLow.isHigh  = false; g_levels.pwLow.valid  = true; g_levels.pwLow.tag  = "PWL";
   }
}

bool SessionHighLow(int startHour, int endHour, double &outHigh, double &outLow)
{
   datetime now = TimeCurrent();
   MqlDateTime dt;
   TimeToStruct(now, dt);
   dt.hour = 0; dt.min = 0; dt.sec = 0;
   datetime dayStart = StructToTime(dt);

   datetime sessStart = dayStart + startHour * 3600;
   datetime sessEnd;
   if(endHour > startHour)
      sessEnd = dayStart + endHour * 3600;
   else
      sessEnd = dayStart + 86400 + endHour * 3600;

   // Jika sesi hari ini belum selesai, gunakan sesi kemarin yang sudah lengkap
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
//  TECHNICAL INDICATORS: WAVETREND & MONEY FLOW
//======================================================================
double CalcHLC3(int shift)
{
   return (iHigh(Symbol(), PERIOD_H1, shift) +
           iLow(Symbol(),  PERIOD_H1, shift) +
           iClose(Symbol(), PERIOD_H1, shift)) / 3.0;
}

double CalcEMA_HLC3(int period, int shift, int maxBarsBack)
{
   double alpha = 2.0 / (period + 1.0);
   int oldest = shift + maxBarsBack;
   double ema = CalcHLC3(oldest);
   for(int i = oldest - 1; i >= shift; i--)
      ema = alpha * CalcHLC3(i) + (1.0 - alpha) * ema;
   return ema;
}

double CalcEMA_Diff(int period, int channelPeriod, int shift, int maxBarsBack)
{
   double alpha = 2.0 / (period + 1.0);
   int oldest = shift + maxBarsBack;
   double firstDiff = MathAbs(CalcHLC3(oldest) - CalcEMA_HLC3(channelPeriod, oldest, 30));
   double ema = firstDiff;
   for(int i = oldest - 1; i >= shift; i--)
   {
      double d = MathAbs(CalcHLC3(i) - CalcEMA_HLC3(channelPeriod, i, 30));
      ema = alpha * d + (1.0 - alpha) * ema;
   }
   return ema;
}

double CalcCI(int shift)
{
   double esa = CalcEMA_HLC3(InpWTChannelLen, shift, 40);
   double de  = CalcEMA_Diff(InpWTChannelLen, InpWTChannelLen, shift, 40);
   if(de <= 0.0) return 0.0;
   return (CalcHLC3(shift) - esa) / (0.015 * de);
}

double CalcEMA_CI(int period, int shift, int maxBarsBack)
{
   double alpha = 2.0 / (period + 1.0);
   int oldest = shift + maxBarsBack;
   double ema = CalcCI(oldest);
   for(int i = oldest - 1; i >= shift; i--)
      ema = alpha * CalcCI(i) + (1.0 - alpha) * ema;
   return ema;
}

double CalcWT1(int shift)
{
   return CalcEMA_CI(InpWTAvgLen, shift, 30);
}

double CalcWT2(int shift)
{
   double sum = 0.0;
   for(int i = 0; i < InpWTSigLen; i++)
      sum += CalcWT1(shift + i);
   return sum / InpWTSigLen;
}

void ComputeWaveTrend(double &wt1_cur, double &wt2_cur, double &wt1_prev, double &wt2_prev)
{
   wt1_cur  = CalcWT1(1);
   wt2_cur  = CalcWT2(1);
   wt1_prev = CalcWT1(2);
   wt2_prev = CalcWT2(2);
}

double g_mf.Compute()
{
   double sumRaw = 0.0;
   int n = InpMFSmooth1;
   for(int i = 1; i <= n; i++)
   {
      double o = iOpen(Symbol(), PERIOD_H1, i);
      double c = iClose(Symbol(), PERIOD_H1, i);
      double h = iHigh(Symbol(), PERIOD_H1, i);
      double l = iLow(Symbol(), PERIOD_H1, i);
      double rng = h - l;
      if(rng <= 0) continue;
      double ocFactor    = (c - o) / rng;
      double rangePos    = ((c - l) - (h - c)) / rng;
      double barPressure = (1.0 - InpMFCloseWeight) * ocFactor + InpMFCloseWeight * rangePos;
      double vol = (double)iVolume(Symbol(), PERIOD_H1, i);
      if(vol <= 0) vol = 1.0;
      sumRaw += barPressure * vol;
   }
   double avg = sumRaw / (double)n;
   return MathMax(-100.0, MathMin(100.0, avg * 100.0));
}

//======================================================================
//  CONFLUENCE SCORING
//======================================================================
double NearestLevelScore(double price, double atr, bool isSupport)
{
   double bestDist = 9999999.0;
   Level levels[8];
   levels[0] = g_levels.pdHigh;  levels[1] = g_levels.pdLow;
   levels[2] = g_levels.pwHigh;  levels[3] = g_levels.pwLow;
   levels[4] = isSupport ? g_levels.asiaLow  : g_levels.asiaHigh;
   levels[5] = isSupport ? g_levels.lonLow   : g_levels.lonHigh;
   levels[6] = isSupport ? g_levels.nyLow    : g_levels.nyHigh;
   levels[7] = isSupport ? g_levels.psLow    : g_levels.psHigh;

   for(int i = 0; i < 8; i++)
   {
      if(!levels[i].valid) continue;
      if(isSupport && levels[i].isHigh) continue;
      if(!isSupport && !levels[i].isHigh) continue;

      double d = MathAbs(price - levels[i].price);
      if(d < bestDist) bestDist = d;
   }

   double tolerance = InpLevelProximityATR * atr;
   if(bestDist <= tolerance) return InpWeightLevel;
   return 0.0;
}

//======================================================================
//  DYNAMIC LIQUIDITY TP LOOKUP (Smart Money Opposing Pools)
//======================================================================
double FindLiquidityTarget(int cmd, double entryPrice, double slDist, string &outTag)
{
   double bestTarget = 0.0;
   double bestDist   = 9999999.0;
   outTag = "Fallback";

   double minRewardDist = InpMinRR * slDist;

   // Koleksi seluruh liquidity pool struktural
   Level pools[10];
   pools[0] = g_levels.pdHigh;  pools[1] = g_levels.pdLow;
   pools[2] = g_levels.pwHigh;  pools[3] = g_levels.pwLow;
   pools[4] = g_levels.asiaHigh; pools[5] = g_levels.asiaLow;
   pools[6] = g_levels.lonHigh;  pools[7] = g_levels.lonLow;
   pools[8] = g_levels.nyHigh;   pools[9] = g_levels.nyLow;

   for(int i = 0; i < 10; i++)
   {
      if(!pools[i].valid) continue;
      double p = pools[i].price;

      // BUY: Mengincar Opposing High Pool di atas harga entri
      if(cmd == OP_BUY && pools[i].isHigh && p > entryPrice)
      {
         double dist = p - entryPrice;
         if(dist >= minRewardDist && dist < bestDist)
         {
            bestDist = dist;
            bestTarget = p;
            outTag = pools[i].tag;
         }
      }
      // SELL: Mengincar Opposing Low Pool di bawah harga entri
      else if(cmd == OP_SELL && !pools[i].isHigh && p < entryPrice)
      {
         double dist = entryPrice - p;
         if(dist >= minRewardDist && dist < bestDist)
         {
            bestDist = dist;
            bestTarget = p;
            outTag = pools[i].tag;
         }
      }
   }

   // Cek juga major swing pivots (PSH / PSL)
   if(cmd == OP_BUY && g_levels.psHigh.valid && g_levels.psHigh.price > entryPrice)
   {
      double dist = g_levels.psHigh.price - entryPrice;
      if(dist >= minRewardDist && dist < bestDist)
      {
         bestDist = dist;
         bestTarget = g_levels.psHigh.price;
         outTag = "PSH";
      }
   }
   else if(cmd == OP_SELL && g_levels.psLow.valid && g_levels.psLow.price < entryPrice)
   {
      double dist = entryPrice - g_levels.psLow.price;
      if(dist >= minRewardDist && dist < bestDist)
      {
         bestDist = dist;
         bestTarget = g_levels.psLow.price;
         outTag = "PSL";
      }
   }

   // Fallback jika tidak ada pool yang memenuhi kriteria R:R
   if(bestTarget <= 0.0)
   {
      bestTarget = (cmd == OP_BUY) ? entryPrice + InpFallbackTP_Pts : entryPrice - InpFallbackTP_Pts;
      outTag = "Fixed 50pts";
   }

   return bestTarget;
}

//======================================================================
//  ORDER MANAGEMENT & LOT SIZING
//======================================================================
double CalcLotSize(double slDistPoints)
{
   double minLot  = MarketInfo(Symbol(), MODE_MINLOT);
   double maxLot  = MarketInfo(Symbol(), MODE_MAXLOT);
   double lotStep = MarketInfo(Symbol(), MODE_LOTSTEP);

   double equity    = AccountEquity();
   double riskMoney = equity * InpRiskPercent / 100.0;
   double tickVal   = MarketInfo(Symbol(), MODE_TICKVALUE);
   double tickSize  = MarketInfo(Symbol(), MODE_TICKSIZE);
   if(tickSize <= 0 || slDistPoints <= 0 || tickVal <= 0) return minLot;

   double valPerUnit = (slDistPoints / tickSize) * tickVal;
   if(valPerUnit <= 0) return minLot;

   double dynLots = riskMoney / valPerUnit;
   dynLots = MathFloor(dynLots / lotStep) * lotStep;
   return MathMax(minLot, MathMin(maxLot, dynLots));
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
         OrderClose(OrderTicket(), OrderLots(), closePrice, 3, clrRed);
      }
   }
}

void OpenTrade(int cmd, double atr)
{
   double price = (cmd == OP_BUY) ? Ask : Bid;
   double slDist = InpSL_Points;

   double sl = (cmd == OP_BUY) ? price - slDist : price + slDist;
   double tp = 0.0;
   string targetTag = "";

   if(InpDynamicTP)
      tp = FindLiquidityTarget(cmd, price, slDist, targetTag);
   else
      tp = (cmd == OP_BUY) ? price + InpFallbackTP_Pts : price - InpFallbackTP_Pts;

   sl = NormalizeDouble(sl, Digits);
   tp = NormalizeDouble(tp, Digits);

   double lots = CalcLotSize(slDist);
   if(lots <= 0) return;

   int ticket = OrderSend(Symbol(), cmd, lots, price, 3, sl, tp, "LT v3 Valbury LiqTP", InpMagic, 0, (cmd == OP_BUY) ? clrGreen : clrRed);
   if(ticket > 0)
      PrintFormat("Trade Opened #%d [%s]: Lots=%.2f Price=%.2f SL=%.2f TP=%.2f [Target: %s]",
                  ticket, (cmd == OP_BUY ? "BUY" : "SELL"), lots, price, sl, tp, targetTag);
}

//======================================================================
//  PROTECTION: Stepped Trailing Stop (+30, +40, Tiap 10 Poin)
//======================================================================
void ManageSteppedTrailing()
{
   if(!InpUseSteppedTrail) return;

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
         double profitPts = Bid - openPrice;

         // Cek apakah profit sudah mencapai batas Break-Even atau lebih
         if(profitPts >= InpBE_Trigger_Pts)
         {
            double targetLock = 0.0; // default BE (Lock +0)

            if(profitPts >= InpStep2_Trigger)
            {
               // Tahap 2 (+40 ke atas): Kunci +20 poin, dan naik tiap kenaikan 10 poin
               double extraSteps = MathFloor((profitPts - InpStep2_Trigger) / InpStepInc_Pts) * InpStepInc_Pts;
               targetLock = InpStep2_Lock + extraSteps;
            }
            else if(profitPts >= InpStep1_Trigger)
            {
               // Tahap 1 (+30 s/d +39.9 poin): Kunci +10 poin
               targetLock = InpStep1_Lock;
            }
            else
            {
               // Tahap 0 (+20 s/d +29.9 poin): Kunci di Entry (Break-Even = 0)
               targetLock = 0.0;
            }

            double targetSL = NormalizeDouble(openPrice + targetLock, Digits);
            if(targetSL > curSL + 0.001) // Hanya geser jika posisi SL lebih menguntungkan
            {
               if(OrderModify(ticket, openPrice, targetSL, curTP, 0, clrBlue))
                  PrintFormat("Stepped Trail BUY #%d: Profit=%.2f pts -> SL moved to %.2f (Locked: +%.2f pts)",
                              ticket, profitPts, targetSL, targetLock);
            }
         }
      }
      else if(type == OP_SELL)
      {
         double profitPts = openPrice - Ask;

         if(profitPts >= InpBE_Trigger_Pts)
         {
            double targetLock = 0.0; // default BE

            if(profitPts >= InpStep2_Trigger)
            {
               double extraSteps = MathFloor((profitPts - InpStep2_Trigger) / InpStepInc_Pts) * InpStepInc_Pts;
               targetLock = InpStep2_Lock + extraSteps;
            }
            else if(profitPts >= InpStep1_Trigger)
            {
               targetLock = InpStep1_Lock;
            }
            else
            {
               targetLock = 0.0;
            }

            double targetSL = NormalizeDouble(openPrice - targetLock, Digits);
            if(curSL == 0 || targetSL < curSL - 0.001)
            {
               if(OrderModify(ticket, openPrice, targetSL, curTP, 0, clrBlue))
                  PrintFormat("Stepped Trail SELL #%d: Profit=%.2f pts -> SL moved to %.2f (Locked: +%.2f pts)",
                              ticket, profitPts, targetSL, targetLock);
            }
         }
      }
   }
}

//======================================================================
//  NEW BAR EVALUATION & COMMENT DASHBOARD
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

   int offset = GetValburyOffset();
   string zoneName = GetValburyZoneName(offset);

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

   int asiaStart = (0  + offset + 24) % 24;
   int asiaEnd   = (6  + offset + 24) % 24;
   int lonStart  = (7  + offset + 24) % 24;
   int lonEnd    = (15 + offset + 24) % 24;
   int nyStart   = (12 + offset + 24) % 24;
   int nyEnd     = (20 + offset + 24) % 24;

   double currentLots = CalcLotSize(InpSL_Points);

   Comment(StringFormat(
      "[VALBURY ASIA FUTURES H1 - DYNAMIC LIQUIDITY TP]\n" +
      "Server Zone: %s (Offset: %+d)\n" +
      "TP Mode: Dynamic Liquidity Pools (PDH/PDL, PWH/PWL, Sessions, Swings)\n" +
      "SL: %.0f pts | Stepped Trail: +30->+10, +40->+20 (BE @ +%.0f)\n" +
      "Sessions: Asia: %02d-%02d | London: %02d-%02d | NewYork: %02d-%02d\n" +
      "Lot: %.2f (Auto: %.2f%% Equity) | Magic: %d\n" +
      "PDH=%.2f PDL=%.2f | PWH=%.2f PWL=%.2f\n" +
      "ASIAH=%.2f ASIAL=%.2f | LONH=%.2f LONL=%.2f | NYH=%.2f NYL=%.2f\n" +
      "PSH=%.2f PSL=%.2f\n" +
      "WT1=%.2f WT2=%.2f | MF=%.2f | ATR=%.2f\n" +
      "BullScore=%.2f BearScore=%.2f (Need: %.2f)",
      zoneName, offset,
      InpSL_Points, InpBE_Trigger_Pts,
      asiaStart, asiaEnd, lonStart, lonEnd, nyStart, nyEnd,
      currentLots, InpRiskPercent,
      InpMagic,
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
   ManageSteppedTrailing();
   CheckNewBarAndTrade();
}
//+------------------------------------------------------------------+

void OnTimer() {
   if(g_license != NULL) g_license.Validate();
}
