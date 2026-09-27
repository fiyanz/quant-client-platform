//+------------------------------------------------------------------+
//|                                                           Hmac.mqh |
//|  MQL5 port of apps/ea-mt4/src/Include/Crypto/Hmac.mqh            |
//|  HMAC-SHA256 for License Validation Protocol v2.                 |
//|                                              Bagus Alfiyan Yusuf |
//+------------------------------------------------------------------+
#property copyright "Bagus Alfiyan Yusuf"
#property strict

#ifndef MACRO_HMAC_MQH
#define MACRO_HMAC_MQH

// Verified against docs/protocol/test-vectors.json: this port must produce
// byte-identical digests to the MQL4 implementation and the server.
class CHmac
{
private:
   // MQL5's CryptEncode always takes a key array, including for the hash
   // methods where the value is ignored:
   //   int CryptEncode(ENUM_CRYPT_METHOD,const uchar&[],const uchar&[],uchar&[])
   // The three-argument form carried over from the MT4 source does not compile
   // against that signature. An empty key is what the hash methods expect.
   static int Hash(ENUM_CRYPT_METHOD method, const uchar &src[], uchar &dst[])
   {
      uchar no_key[];
      return CryptEncode(method, src, no_key, dst);
   }

public:
   static string SHA256(const uchar &data[])
   {
      uchar hash[];
      Hash(CRYPT_HASH_SHA256, data, hash);
      return BytesToHex(hash);
   }

   // Digest-out variant. GenerateNonce() and the terminal-id derivation need
   // the raw bytes, not the hex form. Missing here, so those call sites did not
   // compile -- the MT5 build had never been produced.
   static void SHA256(const uchar &src[], uchar &dst[])
   {
      Hash(CRYPT_HASH_SHA256, src, dst);
   }

   static string ComputeHMAC(const string key, const string message)
   {
      uchar key_bytes[], msg_bytes[];
      StringToBytes(key, key_bytes);
      StringToBytes(message, msg_bytes);

      // A key longer than the 64-byte block is hashed first, per RFC 2104.
      if(ArraySize(key_bytes) > 64)
      {
         uchar hash[];
         Hash(CRYPT_HASH_SHA256, key_bytes, hash);
         ArrayResize(key_bytes, 64);
         for(int i = 0; i < 32; i++) key_bytes[i] = hash[i];
         for(int i = 32; i < 64; i++) key_bytes[i] = 0;
      }
      else if(ArraySize(key_bytes) < 64)
      {
         int old_size = ArraySize(key_bytes);
         ArrayResize(key_bytes, 64);
         for(int i = old_size; i < 64; i++) key_bytes[i] = 0;
      }

      uchar o_key_pad[64];
      uchar i_key_pad[64];
      for(int i = 0; i < 64; i++)
      {
         o_key_pad[i] = (uchar)(key_bytes[i] ^ 0x5c);
         i_key_pad[i] = (uchar)(key_bytes[i] ^ 0x36);
      }

      uchar i_data[];
      ArrayResize(i_data, 64 + ArraySize(msg_bytes));
      ArrayCopy(i_data, i_key_pad, 0, 0, 64);
      ArrayCopy(i_data, msg_bytes, 64, 0, ArraySize(msg_bytes));

      uchar i_hash[];
      Hash(CRYPT_HASH_SHA256, i_data, i_hash);

      uchar o_data[];
      ArrayResize(o_data, 64 + ArraySize(i_hash));
      ArrayCopy(o_data, o_key_pad, 0, 0, 64);
      ArrayCopy(o_data, i_hash, 64, 0, ArraySize(i_hash));

      uchar o_hash[];
      Hash(CRYPT_HASH_SHA256, o_data, o_hash);

      return BytesToHex(o_hash);
   }

   static void StringToBytes(const string str, uchar &bytes[])
   {
      // CP_UTF8 on both platforms, so the digest matches the server's
      // hmac.new(key.encode(), message.encode()) byte for byte.
      int copied = StringToCharArray(str, bytes, 0, WHOLE_ARRAY, CP_UTF8);
      // StringToCharArray counts the terminating null; drop it.
      if(copied > 0) ArrayResize(bytes, copied - 1);
   }

   static string BytesToHex(const uchar &bytes[])
   {
      string hex = "";
      for(int i = 0; i < ArraySize(bytes); i++)
         hex += StringFormat("%02x", bytes[i]);
      return hex;
   }

   /**
    * Runtime self-test against a digest pinned in docs/protocol/test-vectors.json
    * (vector vec-03). CI proves the algorithm is correct, but it cannot prove that
    * *this platform's* CryptEncode agrees. This runs once in OnInit so any
    * disagreement is visible in the Experts log immediately instead of showing
    * up later as a mysterious "Invalid signature" on every account.
    *
    * Returns true when the implementation matches the reference.
    */
   static bool SelfTest(string &details)
   {
      string key    = "key";
      string msg    = "The quick brown fox jumps over the lazy dog";
      string expect = "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8";
      string actual = ComputeHMAC(key, msg);

      if(actual == expect)
      {
         details = "HMAC-SHA256 self-test PASSED";
         return true;
      }

      details = StringFormat(
         "HMAC-SHA256 self-test FAILED.\n  expected: %s\n  actual  : %s\n"
         "The API will reject this terminal's signatures. Do not trade.",
         expect, actual);
      return false;
   }
};

#endif // MACRO_HMAC_MQH
