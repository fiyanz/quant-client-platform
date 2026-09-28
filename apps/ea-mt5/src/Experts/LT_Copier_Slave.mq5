//+------------------------------------------------------------------+
//|                                                        LT_Copier_Slave.mq5 |
//|  Mirrors a master account's trades on this account.               |
//|  Reads signals from the platform's own copier endpoint.           |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property version   "1.00"
#property description "Slave Copier: replicates a master account's positions."
#property strict

#include <Trade\Trade.mqh>
#include "../Include/License/LicenseClient.mqh"
#include "../Include/Net/Copier.mqh"
#include "../Include/Util/Logger.mqh"

#define EA_VERSION "3.20-mt5"

input group "=== License ==="
input string InpLicenseKey = "TRIAL";              // License key from admin (sk_live_...)
input string InpApiUrl      = "https://api.yoursite.com"; // Base URL, must be whitelisted in MT5 options

input group "=== Master to follow ==="
input string InpMasterAccount = "";                // Master account number (leave empty for this account)
input string InpMasterServer  = "";                // Master broker server (empty for this account)

input group "=== Lot sizing (your choice, per account) ==="
enum ENUM_LOT_MODE
{
   LOT_FIXED = 0,       // Use a fixed lot you set
   LOT_MULTIPLIER = 1,  // Master lot x multiplier
   LOT_PROPORTIONAL = 2 // Master lot scaled by balance ratio
};
input ENUM_LOT_MODE InpLotMode          = LOT_FIXED;
input double        InpCustomLotSize    = 0.01;    // Lot when mode = Fixed
input double        InpLotMultiplier    = 1.0;     // Multiplier when mode = Multiplier
input double        InpMasterRefBalance = 10000.0; // Master balance to scale against
input double        InpMaxLotAllowed    = 10.0;    // Hard cap, whatever the mode calculates
input double        InpMinLotAllowed    = 0.01;

input group "=== Execution ==="
input ulong InpSlaveMagic      = 99202609;  // Magic for orders this EA owns
input int   InpSlippagePoints  = 30;        // Tolerated slippage, in points
input bool  InpCopySLTP        = true;      // Copy the master's stop and target
input string InpSymbolSuffix   = "";        // Broker suffix, e.g. "m" if the master is XAUUSD
input bool  InpAllowNewEntries = true;      // Set false to stop opening, while still closing

input group "=== Safety ==="
input int InpPollIntervalMs  = 1000;  // Poll period; 1000ms is enough for H1
input int InpMaxSignalAgeSec = 90;    // Ignore signals older than this. Acting on a stale
                                      // entry is worse than not acting: the market it
                                      // described has already moved on.
input int InpMaxSignalsPerPoll = 20;  // Refuse an implausibly large batch rather than
                                      // firing dozens of orders after a long outage

CTrade         trade;
CLicenseClient *g_license = NULL;
CCopierReceiver *g_receiver = NULL;
CLogger         *g_log = NULL;

struct SlaveMapping
{
   long   masterTicket;
   ulong  slaveTicket;
   string symbol;
   long   lastSignalId;
};

SlaveMapping g_map[];
string g_appliedKeys[];   // signal_key of everything already executed

int      g_totalExecuted  = 0;
int      g_totalSkipped   = 0;
int      g_totalFailed    = 0;
string   g_lastStatus     = "Standby";
datetime g_lastAction     = 0;
string   g_masterAccount  = "";
string   g_masterServer   = "";

//--- JSON ---------------------------------------------------------------------

string JsonString(const string json, const string key)
{
   string needle = "\"" + key + "\":";
   int pos = StringFind(json, needle);
   if(pos < 0) return "";
   pos += StringLen(needle);

   // Skip whitespace so a pretty-printed response parses the same as a compact one.
   while(pos < StringLen(json) && StringGetCharacter(json, pos) == ' ') pos++;
   if(pos >= StringLen(json) || StringGetCharacter(json, pos) != '"') return "";

   pos++;
   int start = pos;
   while(pos < StringLen(json))
   {
      ushort ch = StringGetCharacter(json, pos);
      if(ch == '\\') { pos += 2; continue; }
      if(ch == '"') return StringSubstr(json, start, pos - start);
      pos++;
   }
   return "";
}

double JsonNumber(const string json, const string key, const double fallback = 0.0)
{
   string needle = "\"" + key + "\":";
   int pos = StringFind(json, needle);
   if(pos < 0) return fallback;
   pos += StringLen(needle);
   while(pos < StringLen(json) && StringGetCharacter(json, pos) == ' ') pos++;
   return StringToDouble(StringSubstr(json, pos, 40));
}

//--- Bookkeeping --------------------------------------------------------------

int FindMappingByMaster(const long masterTicket)
{
   for(int i = 0; i < ArraySize(g_map); i++)
      if(g_map[i].masterTicket == masterTicket) return i;
   return -1;
}

int FindMappingBySlave(const ulong slaveTicket)
{
   for(int i = 0; i < ArraySize(g_map); i++)
      if(g_map[i].slaveTicket == slaveTicket) return i;
   return -1;
}

void AddMapping(const long masterTicket, const ulong slaveTicket, const string symbol)
{
   int size = ArraySize(g_map);
   ArrayResize(g_map, size + 1);
   g_map[size].masterTicket = masterTicket;
   g_map[size].slaveTicket  = slaveTicket;
   g_map[size].symbol       = symbol;
   g_map[size].lastSignalId = 0;
}

void RemoveMappingAt(const int index)
{
   int last = ArraySize(g_map) - 1;
   for(int i = index; i < last; i++) g_map[i] = g_map[i + 1];
   ArrayResize(g_map, last);
}

//--- A position this account no longer has is dropped from the map, so a later
//--- signal for it is treated as new rather than as a change to something gone.
void PruneDeadMappings()
{
   for(int i = ArraySize(g_map) - 1; i >= 0; i--)
   {
      if(!PositionSelectByTicket(g_map[i].slaveTicket)) RemoveMappingAt(i);
   }
}

bool AlreadyApplied(const string signalKey)
{
   for(int i = 0; i < ArraySize(g_appliedKeys); i++)
      if(g_appliedKeys[i] == signalKey) return true;
   return false;
}

void MarkApplied(const string signalKey)
{
   // Bounded. A slave running for weeks would otherwise accumulate an unbounded
   // list in memory; only recent keys can plausibly be re-delivered anyway.
   const int MAX_KEYS = 500;
   int size = ArraySize(g_appliedKeys);
   ArrayResize(g_appliedKeys, size + 1);
   g_appliedKeys[size] = signalKey;
   if(size >= MAX_KEYS)
   {
      for(int i = 0; i < size - MAX_KEYS / 2; i++)
         g_appliedKeys[i] = g_appliedKeys[i + MAX_KEYS / 2];
      ArrayResize(g_appliedKeys, MAX_KEYS / 2);
   }
}

//--- Symbol, lot, filling ------------------------------------------------------

string ResolveClientSymbol(const string masterSym)
{
   if(SymbolInfoInteger(masterSym, SYMBOL_SELECT)) return masterSym;

   if(InpSymbolSuffix != "")
   {
      string suffixed = masterSym + InpSymbolSuffix;
      if(SymbolInfoInteger(suffixed, SYMBOL_SELECT)) return suffixed;
   }

   // Brokers name gold differently, and the master may be on a different broker
   // entirely, so the same instrument rarely carries the same ticker.
   if(StringFind(masterSym, "XAUUSD") >= 0 || StringFind(masterSym, "GOLD") >= 0)
   {
      string candidates[] = {"XAUUSDm", "XAUUSD", "GOLD", "XAUUSD.r", "XAUUSDz"};
      for(int i = 0; i < ArraySize(candidates); i++)
         if(SymbolInfoInteger(candidates[i], SYMBOL_SELECT))
         {
            SymbolSelect(candidates[i], true);
            return candidates[i];
         }
   }

   return _Symbol;
}

void ConfigureFillingMode(const string sym)
{
   uint filling = (uint)SymbolInfoInteger(sym, SYMBOL_FILLING_MODE);
   if((filling & SYMBOL_FILLING_FOK) != 0)       trade.SetTypeFilling(ORDER_FILLING_FOK);
   else if((filling & SYMBOL_FILLING_IOC) != 0)  trade.SetTypeFilling(ORDER_FILLING_IOC);
   else                                          trade.SetTypeFilling(ORDER_FILLING_RETURN);
}

double CalculateClientLot(const string sym, const double masterLot)
{
   double lot = InpCustomLotSize;

   if(InpLotMode == LOT_MULTIPLIER)
      lot = masterLot * InpLotMultiplier;
   else if(InpLotMode == LOT_PROPORTIONAL && InpMasterRefBalance > 0)
      lot = masterLot * (AccountInfoDouble(ACCOUNT_BALANCE) / InpMasterRefBalance);

   double minLot  = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
   double maxLot  = SymbolInfoDouble(sym, SYMBOL_VOLUME_MAX);
   double stepLot = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP);

   if(minLot <= 0) minLot = InpMinLotAllowed;
   if(maxLot <= 0) maxLot = InpMaxLotAllowed;

   if(lot < InpMinLotAllowed) lot = InpMinLotAllowed;
   if(lot > InpMaxLotAllowed) lot = InpMaxLotAllowed;
   if(lot < minLot) lot = minLot;
   if(lot > maxLot) lot = maxLot;
   if(stepLot > 0)  lot = MathFloor(lot / stepLot) * stepLot;

   return NormalizeDouble(lot, 2);
}

//--- Execution ----------------------------------------------------------------

void ExecuteOpen(const string key, const string typeStr, const string masterSym,
                 const double masterLot, const double masterSL, const double masterTP,
                 const long masterTicket)
{
   if(!InpAllowNewEntries)
   {
      g_totalSkipped++;
      g_lastStatus = "Entry baru dilewati: InpAllowNewEntries = false";
      return;
   }

   // The mapping is the authority on whether this entry was already copied. The
   // key check in ProcessSignal is about redelivery; this one is about a master
   // that re-announces a position it already announced under a new key.
   if(FindMappingByMaster(masterTicket) >= 0)
   {
      g_totalSkipped++;
      g_lastStatus = StringFormat("Posisi master #%I64d sudah pernah dicopy", masterTicket);
      return;
   }

   string clientSym = ResolveClientSymbol(masterSym);
   ConfigureFillingMode(clientSym);
   trade.SetDeviationInPoints((ulong)InpSlippagePoints);
   trade.SetExpertMagicNumber(InpSlaveMagic);

   double lot = CalculateClientLot(clientSym, masterLot);
   double sl  = InpCopySLTP ? masterSL : 0.0;
   double tp  = InpCopySLTP ? masterTP : 0.0;
   string comment = StringFormat("Copier#%I64d", masterTicket);

   bool ok = false;
   if(typeStr == "buy")
      ok = trade.Buy(lot, clientSym, 0.0, sl, tp, comment);
   else if(typeStr == "sell")
      ok = trade.Sell(lot, clientSym, 0.0, sl, tp, comment);

   if(!ok)
   {
      g_totalFailed++;
      g_lastStatus = StringFormat("Gagal buka: retcode %d (%s)", trade.ResultRetcode(),
                                  trade.ResultRetcodeDescription());
      g_log.Error(g_lastStatus);
      return;
   }

   AddMapping(masterTicket, trade.ResultOrder(), clientSym);
   g_totalExecuted++;
   g_lastAction = TimeCurrent();
   g_lastStatus = StringFormat("Buka %s %.2f lot %s (slave #%I64u)", typeStr, lot, clientSym,
                               trade.ResultOrder());
   PrintFormat("[SLAVE EXEC] OPEN %s %.2f %s | master=%I64d slave=%I64u",
               typeStr, lot, clientSym, masterTicket, trade.ResultOrder());
}

void ExecuteModify(const string masterSym, const double masterSL, const double masterTP,
                   const long masterTicket)
{
   int idx = FindMappingByMaster(masterTicket);
   if(idx < 0)
   {
      g_totalSkipped++;
      return;
   }

   ulong ticket = g_map[idx].slaveTicket;
   if(!PositionSelectByTicket(ticket))
   {
      RemoveMappingAt(idx);
      g_totalSkipped++;
      return;
   }

   // The master may be on a different broker, so its absolute price is not this
   // account's price. Only a stop that is still on the correct side of the market
   // is applied; copying a price that has already been passed would be rejected
   // by the broker or, worse, accepted as protection in the wrong direction.
   double sl = 0.0, tp = 0.0;
   if(InpCopySLTP)
   {
      bool isBuy = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY;
      // The order's own symbol, not _Symbol. The chart symbol is only a default
      // for a freshly attached EA; a position can sit on any symbol the master
      // traded, and comparing a foreign stop against the wrong symbol's price is
      // how protection ends up pointing the wrong way.
      string posSym = PositionGetString(POSITION_SYMBOL);
      double bid = SymbolInfoDouble(posSym, SYMBOL_BID);
      double ask = SymbolInfoDouble(posSym, SYMBOL_ASK);

      if(masterSL > 0)
         sl = (isBuy && masterSL < bid) || (!isBuy && masterSL > ask) ? masterSL : 0.0;
      if(masterTP > 0)
         tp = (isBuy && masterTP > ask) || (!isBuy && masterTP < bid) ? masterTP : 0.0;

      if(sl == 0.0 && tp == 0.0)
      {
         g_totalSkipped++;
         g_lastStatus = "MODIFY diabaikan: harga master sudah tidak berlaku di akun ini";
         return;
      }
   }

   if(!trade.PositionModify(ticket, sl, tp))
   {
      g_totalFailed++;
      g_lastStatus = StringFormat("Gagal modify: retcode %d", trade.ResultRetcode());
      return;
   }

   g_lastAction = TimeCurrent();
   g_lastStatus = StringFormat("Modify SL=%s TP=%s", sl > 0 ? DoubleToString(sl, _Digits) : "-",
                               tp > 0 ? DoubleToString(tp, _Digits) : "-");
   PrintFormat("[SLAVE EXEC] MODIFY slave=%I64u SL=%.5f TP=%.5f", ticket, sl, tp);
}

void ExecuteClose(const long masterTicket)
{
   int idx = FindMappingByMaster(masterTicket);
   if(idx < 0)
   {
      g_totalSkipped++;
      return;
   }

   ulong ticket = g_map[idx].slaveTicket;
   if(!PositionSelectByTicket(ticket))
   {
      RemoveMappingAt(idx);
      return;
   }

   if(!trade.PositionClose(ticket))
   {
      g_totalFailed++;
      g_lastStatus = StringFormat("Gagal tutup: retcode %d", trade.ResultRetcode());
      return;
   }

   RemoveMappingAt(idx);
   g_totalExecuted++;
   g_lastAction = TimeCurrent();
   g_lastStatus = StringFormat("Tutup slave #%I64u", ticket);
   PrintFormat("[SLAVE EXEC] CLOSE slave=%I64u", ticket);
}

void ProcessSignals(const string &payload)
{
   int pos = StringFind(payload, "\"signals\":[");
   if(pos < 0) return;
   pos += StringLen("\"signals\":[");

   int processed = 0;
   while(pos < StringLen(payload))
   {
      // Each element is a flat object; the keys in it are unique, so scanning
      // within the object bounds is enough and avoids a second parse per field.
      int objStart = StringFind(payload, "{", pos);
      if(objStart < 0) break;
      int objEnd = StringFind(payload, "}", objStart);
      if(objEnd < 0) break;
      string obj = StringSubstr(payload, objStart, objEnd - objStart + 1);
      pos = objEnd + 1;

      processed++;
      if(processed > InpMaxSignalsPerPoll)
      {
         // A batch this large means something went wrong upstream or the slave was
         // away a long time. Refusing is deliberate: replaying days of entries
         // into a live account is far worse than missing some.
         g_log.Warn(StringFormat("Batch melebihi batas (%d), sisa sinyal diabaikan",
                                 InpMaxSignalsPerPoll));
         return;
      }

      string key     = JsonString(obj, "signal_key");
      string action  = JsonString(obj, "action");
      string symbol  = JsonString(obj, "symbol");
      double volume  = JsonNumber(obj, "volume");
      double sl      = JsonNumber(obj, "sl");
      double tp      = JsonNumber(obj, "tp");
      long   sentAt  = (long)JsonNumber(obj, "sent_at");

      if(key == "" || action == "") continue;

      // Redelivery after a dropped response must not open a second position.
      if(AlreadyApplied(key))
      {
         g_totalSkipped++;
         continue;
      }

      int age = (int)(TimeCurrent() - sentAt);
      if(sentAt <= 0 || age > InpMaxSignalAgeSec)
      {
         g_totalSkipped++;
         g_lastStatus = StringFormat("Sinyal basi (%d detik) dilewati", age);
         continue;
      }

      // The comment carries the direction and the master ticket, which is the
      // stable handle for a position. The payload has no separate direction or
      // ticket field: keeping one field carrying both means there is no second
      // identity that could disagree with the first.
      string comment = JsonString(obj, "comment");
      string direction = "buy";
      int dashPos = StringFind(comment, "-");
      if(dashPos > 0 && StringSubstr(comment, 0, dashPos) == "sell") direction = "sell";
      int hashPos = StringFind(comment, "#");
      long masterTicket = 0;
      if(hashPos >= 0) masterTicket = (long)StringToInteger(StringSubstr(comment, hashPos + 1));
      if(masterTicket == 0) continue;

      if(action == "open")
         ExecuteOpen(key, direction, symbol, volume, sl, tp, masterTicket);
      else if(action == "modify")
         ExecuteModify(symbol, sl, tp, masterTicket);
      else if(action == "close")
         ExecuteClose(masterTicket);

      MarkApplied(key);
   }
}

void PollSignals()
{
   PruneDeadMappings();

   if(g_receiver == NULL) return;

   string payload;
   if(!g_receiver.Poll(payload))
   {
      // A transport failure is not fatal and must not be retried aggressively:
      // the cursor only moves on a successful parse, so the same signals come
      // back on the next poll.
      g_lastStatus = StringFormat("Polling gagal: %s", g_receiver.LastError());
      return;
   }

   if(StringLen(payload) < 10) return;
   ProcessSignals(payload);
}

//--- Lifecycle ----------------------------------------------------------------

int OnInit()
{
   g_log = new CLogger("Copier", LOG_INFO);

   g_masterAccount = InpMasterAccount != ""
                     ? InpMasterAccount
                     : IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN));
   g_masterServer  = InpMasterServer != ""
                     ? InpMasterServer
                     : AccountInfoString(ACCOUNT_SERVER);

   g_license = new CLicenseClient(InpApiUrl, InpLicenseKey, EA_VERSION);

   // Fail closed, same as the main EA: a slave with no valid licence must not
   // place orders on a client's account.
   if(g_license.Validate() == LIC_INVALID)
   {
      Print("[SLAVE COPIER] License tidak valid. EA tidak akan membuka posisi baru.");
      g_lastStatus = "License invalid";
      EventSetTimer(InpPollIntervalMs);
      return INIT_SUCCEEDED;
   }

   g_receiver = new CCopierReceiver(InpApiUrl, InpLicenseKey, g_masterAccount, g_masterServer,
                                    COPIER_TIMEOUT_MS);
   g_receiver.SetAllowOpen(InpAllowNewEntries);

   trade.SetExpertMagicNumber(InpSlaveMagic);
   trade.SetDeviationInPoints((ulong)InpSlippagePoints);
   trade.SetTypeFillingBySymbol(_Symbol);

   EventSetTimer(InpPollIntervalMs);

   PrintFormat("[SLAVE COPIER] Siap. Mengikuti master %s@%s setiap %d ms. Umur sinyal maks %d detik.",
               g_masterAccount, g_masterServer, InpPollIntervalMs, InpMaxSignalAgeSec);
   return INIT_SUCCEEDED;
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   if(g_receiver != NULL) delete g_receiver;
   if(g_license   != NULL) delete g_license;
   if(g_log       != NULL) delete g_log;
   Comment("");
}

void OnTimer()
{
   // Re-check the licence on the same schedule the master uses. Without it a
   // revoked key would keep copying for as long as the terminal stayed up.
   static datetime lastCheck = 0;
   if(TimeLocal() - lastCheck >= 3 * 3600)
   {
      if(g_license != NULL) g_license.Validate();
      lastCheck = TimeLocal();
   }

   if(g_license != NULL && !g_license.CanTrade())
   {
      // New entries stop, but closes and modifications continue so a lapse never
      // leaves a client unprotected.
      if(g_receiver != NULL) g_receiver.SetAllowOpen(false);
   }

   PollSignals();
   UpdateDashboard();
}

void UpdateDashboard()
{
   int lines = ArraySize(g_map);
   string map = "";
   for(int i = 0; i < lines && i < 5; i++)
      map += StringFormat("  %s #%I64u\\n", g_map[i].symbol, g_map[i].slaveTicket);
   if(lines > 5) map += StringFormat("  ... +%d lagi\\n", lines - 5);

   Comment(StringFormat(
      "LT Copier Slave  |  Master: %s@%s\\n"
      "Dieksekusi: %d   Dilewati: %d   Gagal: %d\\n"
      "Status: %s\\n"
      "Terakhir: %s\\n"
      "%s",
      g_masterAccount, g_masterServer,
      g_totalExecuted, g_totalSkipped, g_totalFailed,
      g_lastStatus,
      g_lastAction > 0 ? TimeToString(g_lastAction, TIME_DATE | TIME_SECONDS) : "-",
      map));
}

void OnTick() {}
