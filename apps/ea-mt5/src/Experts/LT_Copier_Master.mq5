//+------------------------------------------------------------------+
//|                                         LT_v3_2_H1.mq5 (MT5)   |
//| Rule-based SMC EA: WaveTrend + Money Flow + Multi-level Liquidity |
//| Dedicated H1 Asymmetric Risk Edition (Strict SL + Stepped Trail)  |
//|                                                                    |
//| MQL5 port of the production MT4 build, wired to License Validation |
//| Protocol v1 (web dashboard). Trading logic unchanged.               |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property version   "3.20"
#property description "Master Copier: H1 Swing strategy (v3.2) that also publishes its positions to the copy-trade endpoint."
#property strict

// Version reported to the license API. The "-mt5" suffix keeps MT5 usage
// distinguishable per platform on the dashboard without changing Protocol v1:
// the canonical HMAC message is byte-identical, only ea_version differs.
#define EA_VERSION    "3.20-mt5"

#include <Trade\Trade.mqh>
#include <../Include/License/LicenseClient.mqh>
#include "../Include/Net/Copier.mqh"

CTrade trade;
CLicenseClient *g_license;

//======================================================================
//  INPUTS
//======================================================================
input group "=== License ==="
input string InpLicenseKey = "TRIAL";              // License key from admin (sk_live_...)
input string InpApiUrl      = "https://api.yoursite.com"; // License API base URL (must be whitelisted in MT5 options)

input group "=== Copy Trading (Broadcast) ==="
input bool   InpBroadcastEnabled = true;   // Publish this account's positions to the slaves
input bool   InpCopyManualTrades = true;    // Also publish positions you opened by hand (Magic=0)
input string InpMasterKey       = "";      // Shared secret for the copier endpoint (leave empty to disable)
input int    InpBroadcastMs     = 2000;    // How often positions are scanned for changes

input group "=== General ==="
input double InpMinConfluenceScore = 0.30;   // Minimum total score to enter (0.30 = instant entry on every WaveTrend dot)
input int    InpATRPeriod          = 14;     // ATR Period
input double InpSL_ATR             = 1.5;    // SL = x * ATR
input double InpTP_ATR             = 4.5;    // TP = x * ATR (Asymmetric target to capture ~$200 reward)
input double InpBE_ATR             = 1.0;    // Move SL to BE once floating profit >= x*ATR (Risk-free trigger)
input double InpRiskPercent        = 0.25;   // % equity risked per trade (0.25% = $25 USD risk on $10,000 equity)
input ulong  InpMagic              = 20260922;// Magic number for v3.2 H1
input bool   InpOneTradeAtATime    = true;   // Only 1 open trade at a time

input group "=== Trailing Stop (Lock Profit Bertahap) ==="
input bool   InpUseTrailing        = true;   // Enable Stepped Trailing Stop
input double InpTrailStart_ATR     = 1.2;    // Start trailing once floating profit >= x*ATR
input double InpTrailDistance_ATR  = 1.0;    // Wide breathing buffer behind market price (x*ATR ~20 pts Gold)
input double InpTrailStep_ATR      = 0.2;    // Minimum price improvement (x*ATR) before SL is modified again

input group "=== Sessions (BROKER/SERVER time, 0-23h) ==="
input int InpAsiaStartHour   = 2;    // Tokyo/Asia session start
input int InpAsiaEndHour     = 8;
input int InpLondonStartHour = 9;    // London session start
input int InpLondonEndHour   = 17;
input int InpNYStartHour     = 14;   // New York session start
input int InpNYEndHour       = 22;

input group "=== Swing (PSH/PSL) ==="
input int InpSwingLeft  = 30;   // bars to the left that must be lower/higher
input int InpSwingRight = 3;    // bars to the right that must be lower/higher

input group "=== WaveTrend (Market Cipher style) ==="
input int    InpWTChannelLen = 9;
input int    InpWTAvgLen     = 12;
input int    InpWTSigLen     = 3;
input double InpWTExtreme    = 60.0;

input group "=== Money Flow ==="
input int    InpMFSmooth1     = 21;
input int    InpMFSmooth2     = 9;
input double InpMFCloseWeight = 0.5;   // 0 = open-vs-close only, 1 = range-position only

input group "=== Confluence weights (must sum ~1.0) ==="
input double InpWeightWaveTrend = 0.30;
input double InpWeightMoneyFlow = 0.25;
input double InpWeightLevel     = 0.45;
input double InpLevelProximityATR = 1.2; // Proximity to level (x ATR)

//======================================================================
//  GLOBALS
//======================================================================
int atrHandle;
datetime lastBarTime = 0;

struct Level { double price; bool isHigh; bool valid; string tag; };

Level pdHigh, pdLow;
Level pwHigh, pwLow;
Level asiaHigh, asiaLow;
Level lonHigh,  lonLow;
Level nyHigh,   nyLow;
Level psHigh,   psLow;

//======================================================================
//  INIT / DEINIT
//======================================================================
bool IsSupportedSymbol()
{
   return (_Symbol == "XAUUSD" || _Symbol == "XAUUSDm" || _Symbol == "XAUUSD.m");
}

//======================================================================
//  COPY TRADING -- publish this account's positions to the slaves
//======================================================================

//--- One position we have already announced, so a later scan can tell a new
//--- position from one whose stop has been trailed.
struct MasterPublished
{
   ulong    ticket;
   string   symbol;
   double   volume;
   double   sl;
   double   tp;
   datetime openedAt;
};

MasterPublished g_published[];
CCopierPublisher *g_publisher = NULL;

int    g_broadcastSent    = 0;
int    g_broadcastFailed  = 0;
string g_broadcastStatus  = "Broadcast nonaktif";
datetime g_lastBroadcast  = 0;
datetime g_lastLicenseCheck = 0;

int FindPublishedIndex(const ulong ticket)
{
   for(int i = 0; i < ArraySize(g_published); i++)
      if(g_published[i].ticket == ticket) return i;
   return -1;
}

void RemovePublishedAt(const int index)
{
   int last = ArraySize(g_published) - 1;
   for(int i = index; i < last; i++)
      g_published[i] = g_published[i + 1];
   ArrayResize(g_published, last);
}

void RememberPublished(const ulong ticket, const string symbol, const double volume,
                       const double sl, const double tp, const datetime openedAt)
{
   int size = ArraySize(g_published);
   ArrayResize(g_published, size + 1);
   g_published[size].ticket   = ticket;
   g_published[size].symbol   = symbol;
   g_published[size].volume   = volume;
   g_published[size].sl       = sl;
   g_published[size].tp       = tp;
   g_published[size].openedAt = openedAt;
}

//--- Publish the current state of this account.
//---
//--- Runs on a timer rather than on every tick: the scan is a full pass over
//--- open positions, and a tick can arrive many times a second for no new
//--- information. A stop that moved is worth a MODIFY, not a new entry.
void ScanAndBroadcast()
{
   if(g_publisher == NULL) return;

   int       total = PositionsTotal();
   ulong     live[];
   ArrayResize(live, total);
   int       liveCount = 0;
   int       sent = 0;

   for(int i = 0; i < total; i++)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;

      // The EA's own positions, and -- when asked -- positions the operator
      // opened by hand. Magic 0 is what a manual trade carries, so that is the
      // marker; anything else belongs to a different EA and stays out.
      ulong magic = (ulong)PositionGetInteger(POSITION_MAGIC);
      if(magic != InpMagic && (!InpCopyManualTrades || magic != 0)) continue;

      live[liveCount++] = ticket;

      string symbol  = PositionGetString(POSITION_SYMBOL);
      double volume  = PositionGetDouble(POSITION_VOLUME);
      double sl      = PositionGetDouble(POSITION_SL);
      double tp      = PositionGetDouble(POSITION_TP);
      datetime opened = (datetime)PositionGetInteger(POSITION_TIME);
      double price   = PositionGetDouble(POSITION_PRICE_OPEN);
      ENUM_POSITION_TYPE type = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
      string typeStr = (type == POSITION_TYPE_BUY) ? "buy" : "sell";

      int idx = FindPublishedIndex(ticket);
      if(idx < 0)
      {
         // New position -> announce the entry.
         string key = CCopierSignalKey::ForOpen((long)ticket, symbol, volume, sl, tp, opened);
         string comment = StringFormat("%s-%I64u", typeStr, ticket);
         if(g_publisher.Send("open", key, symbol, (long)magic, volume, sl, tp, comment))
         {
            RememberPublished(ticket, symbol, volume, sl, tp, opened);
            sent++;
         }
         else
         {
            g_broadcastFailed++;
         }
      }
      else
      {
         // Known position -> announce a stop move, if it moved.
         // Compared with a tolerance rather than for equality: a stop set to the
         // same price twice is still two broker round-trips with float rounding.
         if(MathAbs(sl - g_published[idx].sl) > 0.0001 || MathAbs(tp - g_published[idx].tp) > 0.0001)
         {
            string key = CCopierSignalKey::ForModify((long)ticket, sl, tp, TimeLocal());
            if(g_publisher.Send("modify", key, symbol, (long)magic, volume, sl, tp, typeStr))
            {
               g_published[idx].sl = sl;
               g_published[idx].tp = tp;
               sent++;
            }
            else
            {
               g_broadcastFailed++;
            }
         }
      }
   }

   // Positions that are gone -> tell the slaves to close.
   for(int j = ArraySize(g_published) - 1; j >= 0; j--)
   {
      ulong ticket = g_published[j].ticket;
      bool stillOpen = false;
      for(int k = 0; k < liveCount; k++)
      {
         if(live[k] == ticket) { stillOpen = true; break; }
      }

      if(!stillOpen)
      {
         string key = CCopierSignalKey::ForClose((long)ticket, TimeLocal());
         if(g_publisher.Send("close", key, g_published[j].symbol, (long)InpMagic,
                             g_published[j].volume, 0, 0, "close"))
            sent++;
         else
            g_broadcastFailed++;

         RemovePublishedAt(j);
      }
   }

   g_broadcastSent += sent;
   g_lastBroadcast = TimeLocal();
   if(g_broadcastFailed > 0)
      g_broadcastStatus = StringFormat("%d terkirim, %d gagal: %s", sent, g_broadcastFailed,
                                       g_publisher.LastError());
   else
      g_broadcastStatus = StringFormat("%d sinyal terkirim", sent);
}

int OnInit()
{
   if(!IsSupportedSymbol())
   {
      Print("Invalid Symbol! This EA is for XAUUSD only. Current: ", _Symbol);
      return INIT_PARAMETERS_INCORRECT;
   }

   // Verify this platform's CryptEncode against a pinned digest before doing
   // anything else. Cheap, and turns a silent signature mismatch into an
   // obvious log line.
   string hmacCheck;
   if(!CHmac::SelfTest(hmacCheck))
   {
      Print("=== LICENSE SELF-TEST ===");
      Print(hmacCheck);
      return INIT_FAILED;
   }

   atrHandle = iATR(_Symbol, PERIOD_H1, InpATRPeriod);
   if(atrHandle == INVALID_HANDLE)
   {
      Print("Failed to create ATR handle");
      return INIT_FAILED;
   }
   trade.SetExpertMagicNumber(InpMagic);
   trade.SetTypeFillingBySymbol(_Symbol);

   // Fail closed: without a valid license the EA does not run at all.
   g_license = new CLicenseClient(InpApiUrl, InpLicenseKey, EA_VERSION);
   if(g_license.Validate() == LIC_INVALID)
   {
      Print("License Invalid! Trading halted. Check InpLicenseKey and InpApiUrl.");
      return INIT_FAILED;
   }

   // MQL5 allows exactly one timer, and the broadcaster needs it far more often
   // than the licence recheck does. So the timer runs at the broadcast interval
   // and the licence is revalidated on a wall-clock schedule inside OnTimer,
   // which keeps the original guarantee: without it the licence would only ever
   // be checked once, at startup, and a revoked key would keep trading until the
   // terminal restarted.
   g_lastLicenseCheck = TimeLocal();
   EventSetTimer(InpBroadcastEnabled ? InpBroadcastMs : 3 * 3600);

   if(InpBroadcastEnabled)
   {
      if(InpMasterKey == "")
      {
         // Not fatal. The strategy still trades; only the copying is off. Failing
         // here would stop a working master because a copying feature was left
         // unconfigured.
         g_broadcastStatus = "Broadcast aktif tapi InpMasterKey kosong -- tidak ada sinyal yang dikirim";
         Print("[MASTER COPIER] InpMasterKey kosong. Strategi tetap berjalan, broadcast dinonaktifkan.");
      }
      else
      {
         g_publisher = new CCopierPublisher(InpApiUrl, InpMasterKey,
                                            IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)),
                                            AccountInfoString(ACCOUNT_SERVER),
                                            COPIER_TIMEOUT_MS);
         PrintFormat("[MASTER COPIER] Broadcast aktif ke %s/v1/copier sebagai akun %s@%s (Salin Manual: %s)",
                     InpApiUrl,
                     IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)),
                     AccountInfoString(ACCOUNT_SERVER),
                     InpCopyManualTrades ? "AKTIF" : "NONAKTIF");
      }
   }

   PrintFormat("Liquidity Tracker v3.2 H1 (MT5) Initialized. License OK. Risk=%.2f%%, SL=%.1f ATR, TP=%.1f ATR, TrailStart=%.1f ATR, TrailDist=%.1f ATR",
      InpRiskPercent, InpSL_ATR, InpTP_ATR, InpTrailStart_ATR, InpTrailDistance_ATR);
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   if(g_license != NULL) delete g_license;
   if(g_publisher != NULL) delete g_publisher;
   IndicatorRelease(atrHandle);
   Comment("");
}

// Serves both schedules: the broadcast scan on every tick of the timer, and the
// licence revalidation on a wall-clock interval.
void OnTimer()
{
   if(g_publisher != NULL) ScanAndBroadcast();

   if(TimeLocal() - g_lastLicenseCheck >= 3 * 3600)
   {
      if(g_license != NULL) g_license.Validate();
      g_lastLicenseCheck = TimeLocal();
   }
}

//======================================================================
//  HELPERS
//======================================================================
double GetATR()
{
   double buf[];
   ArraySetAsSeries(buf, true);
   if(CopyBuffer(atrHandle, 0, 0, 1, buf) <= 0) return 0.0;
   return buf[0];
}

// Highest/lowest H1 high/low between two bar shift indices (inclusive)
bool HighLowBetween(int shiftFrom, int shiftTo, double &outHigh, double &outLow)
{
   if(shiftFrom < shiftTo) { int t = shiftFrom; shiftFrom = shiftTo; shiftTo = t; }
   int count = shiftFrom - shiftTo + 1;
   if(count <= 0) return false;
   double highs[], lows[];
   ArraySetAsSeries(highs, true);
   ArraySetAsSeries(lows, true);
   if(CopyHigh(_Symbol, PERIOD_H1, shiftTo, count, highs) <= 0) return false;
   if(CopyLow(_Symbol, PERIOD_H1, shiftTo, count, lows)   <= 0) return false;
   outHigh = highs[ArrayMaximum(highs)];
   outLow  = lows[ArrayMinimum(lows)];
   return true;
}

//======================================================================
//  LEVEL UPDATES (recomputed once per new H1 bar)
//======================================================================
void UpdatePrevDay()
{
   datetime now = TimeCurrent();
   MqlDateTime dtNow; TimeToStruct(now, dtNow);
   dtNow.hour = 0; dtNow.min = 0; dtNow.sec = 0;
   datetime todayStart = StructToTime(dtNow);
   datetime yestStart  = todayStart - 86400;

   int shiftTodayStart = iBarShift(_Symbol, PERIOD_H1, todayStart, true);
   int shiftYestStart  = iBarShift(_Symbol, PERIOD_H1, yestStart,  true);
   if(shiftTodayStart < 0 || shiftYestStart < 0) return;

   double h, l;
   if(HighLowBetween(shiftYestStart, shiftTodayStart + 1, h, l))
   {
      pdHigh.price = h; pdHigh.isHigh = true;  pdHigh.valid = true; pdHigh.tag = "PDH";
      pdLow.price  = l; pdLow.isHigh  = false; pdLow.valid  = true; pdLow.tag  = "PDL";
   }
}

void UpdatePrevWeek()
{
   datetime now = TimeCurrent();
   MqlDateTime dtNow; TimeToStruct(now, dtNow);
   int daysSinceMonday = (dtNow.day_of_week == 0) ? 6 : (dtNow.day_of_week - 1);
   dtNow.hour = 0; dtNow.min = 0; dtNow.sec = 0;
   datetime thisWeekStart = StructToTime(dtNow) - daysSinceMonday * 86400;
   datetime lastWeekStart = thisWeekStart - 7 * 86400;

   int shiftThisWeek = iBarShift(_Symbol, PERIOD_H1, thisWeekStart, true);
   int shiftLastWeek = iBarShift(_Symbol, PERIOD_H1, lastWeekStart, true);
   if(shiftThisWeek < 0 || shiftLastWeek < 0) return;

   double h, l;
   if(HighLowBetween(shiftLastWeek, shiftThisWeek + 1, h, l))
   {
      pwHigh.price = h; pwHigh.isHigh = true;  pwHigh.valid = true; pwHigh.tag = "PWH";
      pwLow.price  = l; pwLow.isHigh  = false; pwLow.valid  = true; pwLow.tag  = "PWL";
   }
}

bool SessionHighLow(int startHour, int endHour, double &outHigh, double &outLow)
{
   datetime now = TimeCurrent();
   MqlDateTime dt; TimeToStruct(now, dt);
   dt.hour = 0; dt.min = 0; dt.sec = 0;
   datetime dayStart = StructToTime(dt);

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

   int shiftStart = iBarShift(_Symbol, PERIOD_H1, sessStart, true);
   int shiftEnd   = iBarShift(_Symbol, PERIOD_H1, sessEnd,   true);
   if(shiftStart < 0 || shiftEnd < 0) return false;

   return HighLowBetween(shiftStart, shiftEnd, outHigh, outLow);
}

void UpdateSessions()
{
   double h, l;
   if(SessionHighLow(InpAsiaStartHour, InpAsiaEndHour, h, l))
   {
      asiaHigh.price = h; asiaHigh.isHigh = true;  asiaHigh.valid = true; asiaHigh.tag = "ASIAH";
      asiaLow.price  = l; asiaLow.isHigh  = false; asiaLow.valid  = true; asiaLow.tag  = "ASIAL";
   }
   if(SessionHighLow(InpLondonStartHour, InpLondonEndHour, h, l))
   {
      lonHigh.price = h; lonHigh.isHigh = true;  lonHigh.valid = true; lonHigh.tag = "LONH";
      lonLow.price  = l; lonLow.isHigh  = false; lonLow.valid  = true; lonLow.tag  = "LONL";
   }
   if(SessionHighLow(InpNYStartHour, InpNYEndHour, h, l))
   {
      nyHigh.price = h; nyHigh.isHigh = true;  nyHigh.valid = true; nyHigh.tag = "NYH";
      nyLow.price  = l; nyLow.isHigh  = false; nyLow.valid  = true; nyLow.tag  = "NYL";
   }
}

void UpdateSwings()
{
   int total = iBars(_Symbol, PERIOD_H1);
   int maxScan = MathMin(total - InpSwingLeft - InpSwingRight - 1, 2000);
   if(maxScan <= 0) return;

   double highs[], lows[];
   ArraySetAsSeries(highs, true);
   ArraySetAsSeries(lows,  true);
   int needed = maxScan + InpSwingLeft + InpSwingRight + 1;
   if(CopyHigh(_Symbol, PERIOD_H1, 0, needed, highs) <= 0) return;
   if(CopyLow(_Symbol, PERIOD_H1, 0, needed, lows)   <= 0) return;

   bool foundHigh = false, foundLow = false;
   for(int shift = InpSwingRight; shift < maxScan && !(foundHigh && foundLow); shift++)
   {
      if(!foundHigh)
      {
         bool isPivotHigh = true;
         for(int k = 1; k <= InpSwingLeft && isPivotHigh; k++)
            if(shift + k < ArraySize(highs) && highs[shift + k] >= highs[shift]) isPivotHigh = false;
         for(int k = 1; k <= InpSwingRight && isPivotHigh; k++)
            if(shift - k >= 0 && highs[shift - k] >= highs[shift]) isPivotHigh = false;
         if(isPivotHigh)
         {
            psHigh.price = highs[shift]; psHigh.isHigh = true; psHigh.valid = true; psHigh.tag = "PSH";
            foundHigh = true;
         }
      }
      if(!foundLow)
      {
         bool isPivotLow = true;
         for(int k = 1; k <= InpSwingLeft && isPivotLow; k++)
            if(shift + k < ArraySize(lows) && lows[shift + k] <= lows[shift]) isPivotLow = false;
         for(int k = 1; k <= InpSwingRight && isPivotLow; k++)
            if(shift - k >= 0 && lows[shift - k] <= lows[shift]) isPivotLow = false;
         if(isPivotLow)
         {
            psLow.price = lows[shift]; psLow.isHigh = false; psLow.valid = true; psLow.tag = "PSL";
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
   double hi[], lo[], cl[];
   ArraySetAsSeries(hi, true);
   ArraySetAsSeries(lo, true);
   ArraySetAsSeries(cl, true);
   if(CopyHigh(_Symbol, PERIOD_H1, 0, lookback, hi) <= 0) return;
   if(CopyLow(_Symbol, PERIOD_H1, 0, lookback, lo)  <= 0) return;
   if(CopyClose(_Symbol, PERIOD_H1, 0, lookback, cl) <= 0) return;

   int n = ArraySize(hi);
   double src[]; ArrayResize(src, n);
   for(int i = 0; i < n; i++) src[i] = (hi[i] + lo[i] + cl[i]) / 3.0;

   double srcC[]; ArrayResize(srcC, n);
   for(int i = 0; i < n; i++) srcC[i] = src[n - 1 - i];

   double esa[], dev[], ci[], wt1[], wt2[];
   ArrayResize(esa, n); ArrayResize(dev, n); ArrayResize(ci, n);
   ArrayResize(wt1, n); ArrayResize(wt2, n);

   double alphaChan = 2.0 / (InpWTChannelLen + 1.0);
   double alphaAvg  = 2.0 / (InpWTAvgLen + 1.0);

   esa[0] = srcC[0];
   dev[0] = 0;
   ci[0]  = 0;
   wt1[0] = 0;
   for(int i = 1; i < n; i++)
   {
      esa[i] = alphaChan * srcC[i] + (1 - alphaChan) * esa[i - 1];
      double absDev = MathAbs(srcC[i] - esa[i]);
      dev[i] = alphaChan * absDev + (1 - alphaChan) * dev[i - 1];
      ci[i]  = (dev[i] != 0) ? (srcC[i] - esa[i]) / (0.015 * dev[i]) : 0.0;
      wt1[i] = alphaAvg * ci[i] + (1 - alphaAvg) * wt1[i - 1];
   }
   for(int i = 0; i < n; i++)
   {
      if(i < InpWTSigLen - 1) { wt2[i] = wt1[i]; continue; }
      double sum = 0;
      for(int k = 0; k < InpWTSigLen; k++) sum += wt1[i - k];
      wt2[i] = sum / InpWTSigLen;
   }

   wt1_cur  = wt1[n - 1];
   wt2_cur  = wt2[n - 1];
   wt1_prev = wt1[n - 2];
   wt2_prev = wt2[n - 2];
}

//======================================================================
//  MONEY FLOW
//======================================================================
double SmoothSeries(double &src[], int len, int n)
{
   double alpha = 2.0 / (len + 1.0);
   double out = src[0];
   for(int i = 1; i < n; i++) out = alpha * src[i] + (1 - alpha) * out;
   return out;
}

double ComputeMoneyFlow()
{
   int lookback = 100;
   double op[], hi[], lo[], cl[];
   ArraySetAsSeries(op, true); ArraySetAsSeries(hi, true);
   ArraySetAsSeries(lo, true); ArraySetAsSeries(cl, true);
   if(CopyOpen(_Symbol, PERIOD_H1, 0, lookback, op)  <= 0) return 0.0;
   if(CopyHigh(_Symbol, PERIOD_H1, 0, lookback, hi)  <= 0) return 0.0;
   if(CopyLow(_Symbol, PERIOD_H1, 0, lookback, lo)   <= 0) return 0.0;
   if(CopyClose(_Symbol, PERIOD_H1, 0, lookback, cl) <= 0) return 0.0;

   int n = ArraySize(hi);
   double raw[]; ArrayResize(raw, n);
   for(int i = 0; i < n; i++)
   {
      double rng = hi[i] - lo[i];
      double bodyPos   = (rng > 0) ? (cl[i] - op[i]) / rng : 0.0;
      double deltaMult = (rng > 0) ? ((cl[i] - lo[i]) - (hi[i] - cl[i])) / rng : 0.0;
      raw[n - 1 - i] = bodyPos * (1 - InpMFCloseWeight) + deltaMult * InpMFCloseWeight;
   }
   double alpha1 = 2.0 / (InpMFSmooth1 + 1.0);
   double alpha2 = 2.0 / (MathMax(InpMFSmooth2, 2) + 1.0);
   double e1 = raw[0], e2 = raw[0];
   for(int i = 1; i < n; i++)
   {
      e1 = alpha1 * raw[i] + (1 - alpha1) * e1;
      e2 = alpha2 * e1     + (1 - alpha2) * e2;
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
   levels[cnt++] = pdHigh;  levels[cnt++] = pdLow;
   levels[cnt++] = pwHigh;  levels[cnt++] = pwLow;
   levels[cnt++] = asiaHigh;levels[cnt++] = asiaLow;
   levels[cnt++] = lonHigh; levels[cnt++] = lonLow;
   levels[cnt++] = nyHigh;  levels[cnt++] = nyLow;

   for(int i = 0; i < cnt; i++)
   {
      if(!levels[i].valid) continue;
      if(levels[i].isHigh == wantLow) continue;
      double d = MathAbs(price - levels[i].price);
      if(bestDist < 0 || d < bestDist) bestDist = d;
   }
   if(psHigh.valid && psHigh.isHigh == !wantLow) { double d = MathAbs(price - psHigh.price); if(bestDist < 0 || d < bestDist) bestDist = d; }
   if(psLow.valid  && psLow.isHigh  == !wantLow) { double d = MathAbs(price - psLow.price);  if(bestDist < 0 || d < bestDist) bestDist = d; }

   if(bestDist < 0) return 0.0;
   double tolerance = InpLevelProximityATR * atr;
   if(bestDist <= tolerance) return InpWeightLevel;
   return 0.0;
}

//======================================================================
//  TRADING LOGIC — runs once per new H1 bar
//======================================================================
void CheckNewBarAndTrade()
{
   datetime curBarTime = iTime(_Symbol, PERIOD_H1, 0);
   if(curBarTime == lastBarTime) return;
   lastBarTime = curBarTime;

   UpdatePrevDay();
   UpdatePrevWeek();
   UpdateSessions();
   UpdateSwings();

   double atr = GetATR();
   if(atr <= 0) return;

   double wt1_cur, wt2_cur, wt1_prev, wt2_prev;
   ComputeWaveTrend(wt1_cur, wt2_cur, wt1_prev, wt2_prev);
   bool crossUp = (wt1_prev <= wt2_prev) && (wt1_cur > wt2_cur);
   bool crossDn = (wt1_prev >= wt2_prev) && (wt1_cur < wt2_cur);

   double mf = ComputeMoneyFlow();
   double price = iClose(_Symbol, PERIOD_H1, 1);

   double bullScore = 0, bearScore = 0;
   if(crossUp) bullScore += InpWeightWaveTrend;
   if(crossDn) bearScore += InpWeightWaveTrend;
   if(mf > 0)  bullScore += InpWeightMoneyFlow;
   if(mf < 0)  bearScore += InpWeightMoneyFlow;

   bullScore += NearestLevelScore(price, atr, true);
   bearScore += NearestLevelScore(price, atr, false);

   Comment(StringFormat(
      "[LIQUIDITY TRACKER v3.2 - H1 ASYMMETRIC]\nPDH=%.2f PDL=%.2f | PWH=%.2f PWL=%.2f\nASIAH=%.2f ASIAL=%.2f | LONH=%.2f LONL=%.2f | NYH=%.2f NYL=%.2f\nPSH=%.2f PSL=%.2f\nWT1=%.2f WT2=%.2f MF=%.2f\nBullScore=%.2f BearScore=%.2f (need %.2f)",
      pdHigh.price, pdLow.price, pwHigh.price, pwLow.price,
      asiaHigh.price, asiaLow.price, lonHigh.price, lonLow.price, nyHigh.price, nyLow.price,
      psHigh.price, psLow.price, wt1_cur, wt2_cur, mf, bullScore, bearScore, InpMinConfluenceScore));

   if(InpOneTradeAtATime && PositionsTotal() > 0) return;

   if(bullScore >= InpMinConfluenceScore)
      OpenTrade(ORDER_TYPE_BUY, atr);
   else if(bearScore >= InpMinConfluenceScore)
      OpenTrade(ORDER_TYPE_SELL, atr);
}

void OpenTrade(ENUM_ORDER_TYPE type, double atr)
{
   double price = (type == ORDER_TYPE_BUY) ? SymbolInfoDouble(_Symbol, SYMBOL_ASK)
                                           : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double slDist = InpSL_ATR * atr;
   double tpDist = InpTP_ATR * atr;
   double sl = (type == ORDER_TYPE_BUY) ? price - slDist : price + slDist;
   double tp = (type == ORDER_TYPE_BUY) ? price + tpDist : price - tpDist;

   double lots = CalcLotSize(slDist);
   if(lots <= 0) return;

   if(type == ORDER_TYPE_BUY)
      trade.Buy(lots, _Symbol, price, sl, tp, "LiquidityTracker v3.2 H1");
   else
      trade.Sell(lots, _Symbol, price, sl, tp, "LiquidityTracker v3.2 H1");
}

double CalcLotSize(double slDistPoints)
{
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double riskMoney = equity * InpRiskPercent / 100.0;
   double tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   double tickSize  = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   if(tickSize <= 0 || slDistPoints <= 0) return 0.0;
   double valuePerUnit = (slDistPoints / tickSize) * tickValue;
   if(valuePerUnit <= 0) return 0.0;
   double lots = riskMoney / valuePerUnit;

   double minLot  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double maxLot  = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double lotStep = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   lots = MathFloor(lots / lotStep) * lotStep;
   lots = MathMax(minLot, MathMin(maxLot, lots));
   return lots;
}

//======================================================================
//  BREAK-EVEN MANAGEMENT — runs every tick
//======================================================================
void ManageBreakEven()
{
   double atr = GetATR();
   if(atr <= 0) return;
   double beTrigger = InpBE_ATR * atr;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(!PositionSelectByTicket(ticket)) continue;
      if(PositionGetInteger(POSITION_MAGIC) != (long)InpMagic) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;

      double openPrice = PositionGetDouble(POSITION_PRICE_OPEN);
      double curSL      = PositionGetDouble(POSITION_SL);
      double curTP      = PositionGetDouble(POSITION_TP);
      long   type        = PositionGetInteger(POSITION_TYPE);

      if(type == POSITION_TYPE_BUY)
      {
         double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
         if(bid - openPrice >= beTrigger && curSL < openPrice)
            trade.PositionModify(ticket, openPrice, curTP);
      }
      else if(type == POSITION_TYPE_SELL)
      {
         double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
         if(openPrice - ask >= beTrigger && (curSL > openPrice || curSL == 0))
            trade.PositionModify(ticket, openPrice, curTP);
      }
   }
}

//======================================================================
//  STEPPED TRAILING STOP MANAGEMENT — runs every tick
//======================================================================
void ManageTrailing()
{
   if(!InpUseTrailing) return;
   double atr = GetATR();
   if(atr <= 0) return;

   double trailStart = InpTrailStart_ATR * atr;
   double trailDist  = InpTrailDistance_ATR * atr;
   double trailStep  = InpTrailStep_ATR * atr;

   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(!PositionSelectByTicket(ticket)) continue;
      if(PositionGetInteger(POSITION_MAGIC) != (long)InpMagic) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;

      double openPrice = PositionGetDouble(POSITION_PRICE_OPEN);
      double curSL      = PositionGetDouble(POSITION_SL);
      double curTP      = PositionGetDouble(POSITION_TP);
      long   type        = PositionGetInteger(POSITION_TYPE);

      if(type == POSITION_TYPE_BUY)
      {
         double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
         if(bid - openPrice >= trailStart)
         {
            double newSL = NormalizeDouble(bid - trailDist, _Digits);
            if(newSL > curSL + trailStep)
               trade.PositionModify(ticket, newSL, curTP);
         }
      }
      else if(type == POSITION_TYPE_SELL)
      {
         double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
         if(openPrice - ask >= trailStart)
         {
            double newSL = NormalizeDouble(ask + trailDist, _Digits);
            if(curSL == 0 || newSL < curSL - trailStep)
               trade.PositionModify(ticket, newSL, curTP);
         }
      }
   }
}

//======================================================================
//  MAIN
//======================================================================
void OnTick()
{
   // Open positions are always managed, even when the license is not valid:
   // stop-loss, take-profit and trailing keep running so a lapse never leaves
   // an unprotected position. Only NEW entries are blocked (fail closed).
   ManageBreakEven();
   ManageTrailing();

   if(g_license == NULL || !g_license.CanTrade())
   {
      Comment("License invalid or expired. New trades are halted.\nOpen positions are still managed.");
      return;
   }

   CheckNewBarAndTrade();
}
