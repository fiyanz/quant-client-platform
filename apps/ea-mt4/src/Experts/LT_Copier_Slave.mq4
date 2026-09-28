//+------------------------------------------------------------------+
//|                                                  LT_Copier_Slave.mq4 |
//|  Mirrors a master account's trades on this account (MetaTrader 4). |
//|  Reads signals from the platform's own copier endpoint.           |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property version   "1.00"
#property description "Slave Copier: replicates a master account's positions."
#property strict

#include "../Include/License/LicenseClient.mqh"
#include "../Include/Net/Copier.mqh"
#include "../Include/Util/Logger.mqh"

#define EA_VERSION "3.20-mt4"

extern string InpLicenseKey   = "TRIAL";
extern string InpApiUrl       = "https://api.yoursite.com";

extern string InpMasterAccount = "";
extern string InpMasterServer  = "";

enum ENUM_LOT_MODE {
    LOT_FIXED = 0,
    LOT_MULTIPLIER = 1,
    LOT_PROPORTIONAL = 2
};
extern ENUM_LOT_MODE InpLotMode          = LOT_FIXED;
extern double        InpCustomLotSize    = 0.01;
extern double        InpLotMultiplier    = 1.0;
extern double        InpMasterRefBalance = 10000.0;
extern double        InpMaxLotAllowed    = 10.0;
extern double        InpMinLotAllowed    = 0.01;

extern int    InpSlaveMagic      = 99202609;
extern int    InpSlippagePoints  = 30;
extern bool   InpCopySLTP        = true;
extern string InpSymbolSuffix    = "";
extern bool   InpAllowNewEntries = true;

extern int InpPollIntervalMs    = 1000;
extern int InpMaxSignalAgeSec   = 90;
extern int InpMaxSignalsPerPoll = 20;

//--- State --------------------------------------------------------------------
// MT4 has no order/position split: an open trade and its ticket are the same
// thing, addressed through OrdersTotal() and OrderSelect(). The mapping below is
// therefore a list of our own tickets, not positions.

struct SlaveOrder {
    int    masterTicket;
    int    slaveTicket;
    string symbol;
};

SlaveOrder       g_map[];
string           g_appliedKeys[];
CLicenseClient  *g_license   = NULL;
CCopierReceiver  *g_receiver  = NULL;
CLogger         *g_log       = NULL;

int      g_totalExecuted = 0;
int      g_totalSkipped  = 0;
int      g_totalFailed   = 0;
string   g_lastStatus    = "Standby";
datetime g_lastAction    = 0;
string   g_masterAccount = "";
string   g_masterServer  = "";

//--- JSON ---------------------------------------------------------------------

string JsonString(const string json, const string key) {
    string needle = "\"" + key + "\":";
    int pos = StringFind(json, needle);
    if(pos < 0) return "";
    pos += StringLen(needle);

    while(pos < StringLen(json) && StringGetCharacter(json, pos) == ' ') pos++;
    if(pos >= StringLen(json) || StringGetCharacter(json, pos) != '"') return "";

    pos++;
    int start = pos;
    while(pos < StringLen(json)) {
        ushort ch = StringGetCharacter(json, pos);
        if(ch == '\\') { pos += 2; continue; }
        if(ch == '"') return StringSubstr(json, start, pos - start);
        pos++;
    }
    return "";
}

double JsonNumber(const string json, const string key, const double fallback) {
    string needle = "\"" + key + "\":";
    int pos = StringFind(json, needle);
    if(pos < 0) return fallback;
    pos += StringLen(needle);
    while(pos < StringLen(json) && StringGetCharacter(json, pos) == ' ') pos++;
    return (double)StringToDouble(StringSubstr(json, pos, 40));
}

//--- Bookkeeping --------------------------------------------------------------

int FindMappingByMaster(const int masterTicket) {
    for(int i = 0; i < ArraySize(g_map); i++)
        if(g_map[i].masterTicket == masterTicket) return i;
    return -1;
}

void AddMapping(const int masterTicket, const int slaveTicket, const string symbol) {
    int size = ArraySize(g_map);
    ArrayResize(g_map, size + 1);
    g_map[size].masterTicket = masterTicket;
    g_map[size].slaveTicket  = slaveTicket;
    g_map[size].symbol       = symbol;
}

void RemoveMappingAt(const int index) {
    int last = ArraySize(g_map) - 1;
    for(int i = index; i < last; i++) g_map[i] = g_map[i + 1];
    ArrayResize(g_map, last);
}

//--- Our own ticket is only kept while MT4 still holds it as an open trade. A
//--- ticket that has been closed or removed must not be treated as live, or a
//--- later signal would be applied to something that is gone.
bool SlaveOrderAlive(const int ticket) {
    return OrderSelect(ticket, SELECT_BY_TICKET, MODE_TRADES);
}

void PruneDeadMappings() {
    for(int i = ArraySize(g_map) - 1; i >= 0; i--)
        if(!SlaveOrderAlive(g_map[i].slaveTicket)) RemoveMappingAt(i);
}

bool AlreadyApplied(const string signalKey) {
    for(int i = 0; i < ArraySize(g_appliedKeys); i++)
        if(g_appliedKeys[i] == signalKey) return true;
    return false;
}

void MarkApplied(const string signalKey) {
    const int MAX_KEYS = 500;
    int size = ArraySize(g_appliedKeys);
    ArrayResize(g_appliedKeys, size + 1);
    g_appliedKeys[size] = signalKey;
    if(size >= MAX_KEYS) {
        for(int i = 0; i < size - MAX_KEYS / 2; i++)
            g_appliedKeys[i] = g_appliedKeys[i + MAX_KEYS / 2];
        ArrayResize(g_appliedKeys, MAX_KEYS / 2);
    }
}

//--- Symbol, lot, filling ------------------------------------------------------

string ResolveClientSymbol(const string masterSym) {
    if(SymbolInfoInteger(masterSym, SYMBOL_SELECT)) return masterSym;

    if(InpSymbolSuffix != "") {
        string suffixed = masterSym + InpSymbolSuffix;
        if(SymbolInfoInteger(suffixed, SYMBOL_SELECT)) return suffixed;
    }

    // The master may sit on a different broker, where the same instrument rarely
    // carries the same ticker.
    if(StringFind(masterSym, "XAUUSD") >= 0 || StringFind(masterSym, "GOLD") >= 0) {
        string candidates[] = {"XAUUSDm", "XAUUSD", "GOLD", "XAUUSD.r", "XAUUSDz"};
        for(int i = 0; i < ArraySize(candidates); i++)
            if(SymbolInfoInteger(candidates[i], SYMBOL_SELECT)) {
                SymbolSelect(candidates[i], true);
                return candidates[i];
            }
    }

    return Symbol();
}

double CalculateClientLot(const string sym, const double masterLot) {
    double lot = InpCustomLotSize;

    if(InpLotMode == LOT_MULTIPLIER)
        lot = masterLot * InpLotMultiplier;
    else if(InpLotMode == LOT_PROPORTIONAL && InpMasterRefBalance > 0)
        lot = masterLot * (AccountBalance() / InpMasterRefBalance);

    double minLot  = MarketInfo(sym, MODE_MINLOT);
    double maxLot  = MarketInfo(sym, MODE_MAXLOT);
    double stepLot = MarketInfo(sym, MODE_LOTSTEP);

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

void ExecuteOpen(const string direction, const string masterSym, const double masterLot,
                 const double masterSL, const double masterTP, const int masterTicket) {
    if(!InpAllowNewEntries) {
        g_totalSkipped++;
        g_lastStatus = "Entry baru dilewati: InpAllowNewEntries = false";
        return;
    }

    // The mapping is the authority on whether this entry was already copied. The
    // key check in ProcessSignals is about redelivery; this one is about a master
    // re-announcing a position it already announced under a different key.
    if(FindMappingByMaster(masterTicket) >= 0) {
        g_totalSkipped++;
        g_lastStatus = StringFormat("Posisi master #%d sudah pernah dicopy", masterTicket);
        return;
    }

    string sym = ResolveClientSymbol(masterSym);
    if(SymbolInfoInteger(sym, SYMBOL_SELECT) == 0) {
        g_totalFailed++;
        g_lastStatus = StringFormat("Simbol %s tidak tersedia di akun ini", sym);
        g_log.Error(g_lastStatus);
        return;
    }

    int    cmd   = (direction == "buy") ? OP_BUY : OP_SELL;
    double price = (cmd == OP_BUY) ? MarketInfo(sym, MODE_ASK) : MarketInfo(sym, MODE_BID);
    double sl    = InpCopySLTP ? masterSL : 0.0;
    double tp    = InpCopySLTP ? masterTP : 0.0;
    double lots  = CalculateClientLot(sym, masterLot);
    string comment = StringFormat("Copier#%d", masterTicket);

    // A stop copied from another broker can already be on the wrong side of this
    // account's price. OrderSend would reject it, or accept protection in the
    // wrong direction, so check before sending rather than after.
    if(sl > 0 && ((cmd == OP_BUY && sl >= price) || (cmd == OP_SELL && sl <= price))) sl = 0.0;
    if(tp > 0 && ((cmd == OP_BUY && tp <= price) || (cmd == OP_SELL && tp >= price))) tp = 0.0;

    ResetLastError();
    int ticket = OrderSend(sym, cmd, lots, price, InpSlippagePoints, sl, tp,
                           comment, InpSlaveMagic, 0,
                           (cmd == OP_BUY) ? clrGreen : clrRed);

    if(ticket < 0) {
        g_totalFailed++;
        g_lastStatus = StringFormat("Gagal buka: error %d", GetLastError());
        g_log.Error(g_lastStatus);
        return;
    }

    AddMapping(masterTicket, ticket, sym);
    g_totalExecuted++;
    g_lastAction = TimeCurrent();
    g_lastStatus = StringFormat("Buka %s %.2f lot %s (order #%d)", direction, lots, sym, ticket);
    PrintFormat("[SLAVE EXEC] OPEN %s %.2f %s | master=%d slave=%d", direction, lots, sym, masterTicket, ticket);
}

void ExecuteModify(const double masterSL, const double masterTP, const int masterTicket) {
    int idx = FindMappingByMaster(masterTicket);
    if(idx < 0) { g_totalSkipped++; return; }

    int ticket = g_map[idx].slaveTicket;
    if(!OrderSelect(ticket, SELECT_BY_TICKET, MODE_TRADES)) {
        RemoveMappingAt(idx);
        g_totalSkipped++;
        return;
    }

    // Unlike MQL5, MT4 has no PositionModify: the open price must be read back
    // and passed alongside, and omitting it makes the broker reject the call.
    double openPrice = OrderOpenPrice();
    double currentSL = OrderStopLoss();
    double currentTP = OrderTakeProfit();
    int    cmd       = OrderType();
    string sym       = OrderSymbol();

    double sl = currentSL;
    double tp = currentTP;

    if(InpCopySLTP) {
        // MarketInfo, not the bare Ask/Bid globals: those are the chart symbol's
        // prices, and the order may sit on a different one.
        double bid = MarketInfo(sym, MODE_BID);
        double ask = MarketInfo(sym, MODE_ASK);

        if(masterSL > 0) {
            // Only a stop still on the correct side of this market is applied.
            double candidate = ((cmd == OP_BUY && masterSL < bid) || (cmd == OP_SELL && masterSL > ask))
                               ? masterSL : 0.0;
            if(candidate > 0) sl = candidate;
        }
        if(masterTP > 0) {
            double candidate = ((cmd == OP_BUY && masterTP > ask) || (cmd == OP_SELL && masterTP < bid))
                               ? masterTP : 0.0;
            if(candidate > 0) tp = candidate;
        }
    }

    if(MathAbs(sl - currentSL) < 0.0001 && MathAbs(tp - currentTP) < 0.0001) {
        g_totalSkipped++;
        return;
    }

    ResetLastError();
    if(!OrderModify(ticket, openPrice, sl, tp, 0, clrBlue)) {
        g_totalFailed++;
        g_lastStatus = StringFormat("Gagal modify order #%d: error %d", ticket, GetLastError());
        return;
    }

    g_lastAction = TimeCurrent();
    g_lastStatus = StringFormat("Modify order #%d", ticket);
    PrintFormat("[SLAVE EXEC] MODIFY slave=%d SL=%.5f TP=%.5f", ticket, sl, tp);
}

void ExecuteClose(const int masterTicket) {
    int idx = FindMappingByMaster(masterTicket);
    if(idx < 0) { g_totalSkipped++; return; }

    int ticket = g_map[idx].slaveTicket;
    if(!OrderSelect(ticket, SELECT_BY_TICKET, MODE_TRADES)) {
        RemoveMappingAt(idx);
        return;
    }

    ResetLastError();
    if(!OrderClose(ticket, OrderLots(), OrderClosePrice(), InpSlippagePoints, clrOrange)) {
        g_totalFailed++;
        g_lastStatus = StringFormat("Gagal tutup order #%d: error %d", ticket, GetLastError());
        return;
    }

    RemoveMappingAt(idx);
    g_totalExecuted++;
    g_lastAction = TimeCurrent();
    g_lastStatus = StringFormat("Tutup order #%d", ticket);
    PrintFormat("[SLAVE EXEC] CLOSE slave=%d", ticket);
}

void ProcessSignals(const string &payload) {
    int pos = StringFind(payload, "\"signals\":[");
    if(pos < 0) return;
    pos += StringLen("\"signals\":[");

    int processed = 0;
    while(pos < StringLen(payload)) {
        int objStart = StringFind(payload, "{", pos);
        if(objStart < 0) break;
        int objEnd = StringFind(payload, "}", objStart);
        if(objEnd < 0) break;
        string obj = StringSubstr(payload, objStart, objEnd - objStart + 1);
        pos = objEnd + 1;

        processed++;
        if(processed > InpMaxSignalsPerPoll) {
            // A batch this large means the slave was away a long time. Refusing is
            // deliberate: replaying days of entries into a live account is far worse
            // than missing some.
            g_log.Warn(StringFormat("Batch melebihi batas (%d), sisa sinyal diabaikan", InpMaxSignalsPerPoll));
            return;
        }

        string key    = JsonString(obj, "signal_key");
        string action = JsonString(obj, "action");
        string symbol = JsonString(obj, "symbol");
        double volume = JsonNumber(obj, "volume", 0);
        double sl     = JsonNumber(obj, "sl", 0);
        double tp     = JsonNumber(obj, "tp", 0);
        int    sentAt = (int)JsonNumber(obj, "sent_at", 0);

        if(key == "" || action == "") continue;

        // Redelivery after a dropped response must not open a second position.
        if(AlreadyApplied(key)) { g_totalSkipped++; continue; }

        int age = (int)(TimeCurrent() - sentAt);
        if(sentAt <= 0 || age > InpMaxSignalAgeSec) {
            g_totalSkipped++;
            g_lastStatus = StringFormat("Sinyal basi (%d detik) dilewati", age);
            continue;
        }

        // The comment carries the direction and the master ticket together, so
        // there is no second field that could disagree with them.
        string comment   = JsonString(obj, "comment");
        string direction = "buy";
        int dashPos = StringFind(comment, "-");
        if(dashPos > 0 && StringSubstr(comment, 0, dashPos) == "sell") direction = "sell";
        int hashPos = StringFind(comment, "#");
        int masterTicket = 0;
        if(hashPos >= 0) masterTicket = (int)StringToInteger(StringSubstr(comment, hashPos + 1));
        if(masterTicket == 0) continue;

        if(action == "open")         ExecuteOpen(direction, symbol, volume, sl, tp, masterTicket);
        else if(action == "modify")  ExecuteModify(sl, tp, masterTicket);
        else if(action == "close")   ExecuteClose(masterTicket);

        MarkApplied(key);
    }
}

void PollSignals() {
    PruneDeadMappings();
    if(g_receiver == NULL) return;

    string payload;
    if(!g_receiver.Poll(payload)) {
        // A transport failure is not fatal and must not be retried aggressively:
        // the cursor only advances on a successful parse, so the same signals come
        // back on the next poll.
        g_lastStatus = StringFormat("Polling gagal: %s", g_receiver.LastError());
        return;
    }

    if(StringLen(payload) < 10) return;
    ProcessSignals(payload);
}

void UpdateDashboard() {
    int lines = ArraySize(g_map);
    string map = "";
    for(int i = 0; i < lines && i < 5; i++)
        map += StringFormat("  %s #%d\n", g_map[i].symbol, g_map[i].slaveTicket);
    if(lines > 5) map += StringFormat("  ... +%d lagi\n", lines - 5);

    Comment(StringFormat(
        "LT Copier Slave (MT4)  |  Master: %s@%s\n"
        "Dieksekusi: %d   Dilewati: %d   Gagal: %d\n"
        "Status: %s\n"
        "Terakhir: %s\n"
        "%s",
        g_masterAccount, g_masterServer,
        g_totalExecuted, g_totalSkipped, g_totalFailed,
        g_lastStatus,
        g_lastAction > 0 ? TimeToString(g_lastAction, TIME_DATE | TIME_SECONDS) : "-",
        map));
}

//--- Lifecycle ----------------------------------------------------------------

int OnInit() {
    g_log = new CLogger("Copier", LOG_INFO);

    g_masterAccount = InpMasterAccount != "" ? InpMasterAccount : IntegerToString(AccountNumber());
    g_masterServer  = InpMasterServer  != "" ? InpMasterServer  : AccountServer();

    g_license = new CLicenseClient(InpApiUrl, InpLicenseKey, EA_VERSION);

    // Fail closed, as the main EA does: a slave with no valid licence must not
    // place orders on a client's account.
    if(g_license.Validate() == LIC_INVALID) {
        Print("[SLAVE COPIER] License tidak valid. EA tidak akan membuka posisi baru.");
        g_lastStatus = "License invalid";
        EventSetTimer(InpPollIntervalMs);
        return INIT_SUCCEEDED;
    }

    g_receiver = new CCopierReceiver(InpApiUrl, InpLicenseKey, g_masterAccount, g_masterServer,
                                     COPIER_TIMEOUT_MS);
    g_receiver.SetAllowOpen(InpAllowNewEntries);

    EventSetTimer(InpPollIntervalMs);

    PrintFormat("[SLAVE COPIER] Siap. Mengikuti master %s@%s setiap %d ms. Umur sinyal maks %d detik.",
                g_masterAccount, g_masterServer, InpPollIntervalMs, InpMaxSignalAgeSec);
    return INIT_SUCCEEDED;
}

void OnDeinit(const int reason) {
    EventKillTimer();
    if(g_receiver != NULL) delete g_receiver;
    if(g_license   != NULL) delete g_license;
    if(g_log       != NULL) delete g_log;
    Comment("");
}

void OnTimer() {
    static datetime lastCheck = 0;
    if(TimeLocal() - lastCheck >= 3 * 3600) {
        if(g_license != NULL) g_license.Validate();
        lastCheck = TimeLocal();
    }

    if(g_license != NULL && !g_license.CanTrade()) {
        // New entries stop, closes and modifications continue: a lapse must never
        // leave a client unable to get out of the market.
        if(g_receiver != NULL) g_receiver.SetAllowOpen(false);
    }

    PollSignals();
    UpdateDashboard();
}

void OnTick() { }
