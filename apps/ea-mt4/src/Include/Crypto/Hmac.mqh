//+------------------------------------------------------------------+
//|                                                         Hmac.mqh |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property strict

#ifndef MACRO_HMAC_MQH
#define MACRO_HMAC_MQH

class CHmac {
private:
    // MQL4's CryptEncode also takes a key argument, even for the hash methods
    // where its value is ignored. The three-argument form this file started with
    // does not compile. An empty key is what the hash methods expect.
    static int Hash(const uchar &src[], uchar &dst[]) {
        uchar noKey[];
        return CryptEncode(CRYPT_HASH_SHA256, src, noKey, dst);
    }

public:
    static string SHA256(const uchar &data[]) {
        uchar hash[];
        Hash(data, hash);
        return BytesToHex(hash);
    }

    // Digest-out variant. GenerateNonce() and the terminal-id derivation both
    // need the raw bytes, not the hex form. It was missing, so those call sites
    // did not compile -- which is why the MT4 build had never been produced.
    static void SHA256(const uchar &src[], uchar &dst[]) {
        Hash(src, dst);
    }

    static string ComputeHMAC(const string key, const string message) {
        uchar key_bytes[], msg_bytes[];
        StringToBytes(key, key_bytes);
        StringToBytes(message, msg_bytes);

        // pad key to 64 bytes
        if(ArraySize(key_bytes) > 64) {
            uchar hash[];
            Hash(key_bytes, hash);
            ArrayResize(key_bytes, 64);
            for(int i=0; i<32; i++) key_bytes[i] = hash[i];
            for(int i=32; i<64; i++) key_bytes[i] = 0;
        } else if(ArraySize(key_bytes) < 64) {
            int old_size = ArraySize(key_bytes);
            ArrayResize(key_bytes, 64);
            for(int i=old_size; i<64; i++) key_bytes[i] = 0;
        }

        uchar o_key_pad[64];
        uchar i_key_pad[64];
        for(int i=0; i<64; i++) {
            o_key_pad[i] = (uchar)(key_bytes[i] ^ 0x5c);
            i_key_pad[i] = (uchar)(key_bytes[i] ^ 0x36);
        }

        uchar i_data[];
        ArrayResize(i_data, 64 + ArraySize(msg_bytes));
        ArrayCopy(i_data, i_key_pad, 0, 0, 64);
        ArrayCopy(i_data, msg_bytes, 64, 0, ArraySize(msg_bytes));

        uchar i_hash[];
        Hash(i_data, i_hash);

        uchar o_data[];
        ArrayResize(o_data, 64 + ArraySize(i_hash));
        ArrayCopy(o_data, o_key_pad, 0, 0, 64);
        ArrayCopy(o_data, i_hash, 64, 0, ArraySize(i_hash));

        uchar o_hash[];
        Hash(o_data, o_hash);

        return BytesToHex(o_hash);
    }

    static void StringToBytes(const string str, uchar &bytes[]) {
        StringToCharArray(str, bytes, 0, WHOLE_ARRAY, CP_UTF8);
        if(ArraySize(bytes) > 0) ArrayResize(bytes, ArraySize(bytes)-1); // remove null terminator
    }

    static string BytesToHex(const uchar &bytes[]) {
        string hex = "";
        for(int i=0; i<ArraySize(bytes); i++) {
            hex += StringFormat("%02x", bytes[i]);
        }
        return hex;
    }
};

#endif
