#!/usr/bin/env python3
"""Demo av det intelligenta cache-systemet"""

import os
import sys
import time
from datetime import datetime

# Add trading-bot-v2 to path
sys.path.append('trading-bot-v2')

from dataset.build_trading_dataset import TradingDatasetBuilder

def demo_cache_system():
    """Demonstrera cache-systemets funktionalitet"""
    
    print("🚀 DEMO: Intelligent Caching System för Trading Data")
    print("=" * 60)
    
    # Scenario 1: Ingen API-nyckel - använd endast cache
    print("\n📋 SCENARIO 1: Endast Cache (ingen API-nyckel)")
    print("-" * 40)
    
    builder_no_api = TradingDatasetBuilder()
    print("Lista cache-innehåll:")
    builder_no_api.list_cache()
    
    print("\nFörsöker bygga dataset från cache...")
    try:
        builder_no_api.build_multi_asset_dataset()
        print("✅ Dataset byggt från cache!")
    except Exception as e:
        print(f"❌ Fel: {e}")
    
    # Scenario 2: Med API-nyckel men använd cache först
    print("\n📋 SCENARIO 2: API + Cache (cache prioritet)")
    print("-" * 40)
    
    # Sätt API-nyckel i miljövariabel för detta test
    os.environ['TWELVE_DATA_API_KEY'] = '20489448e1c74604a7c1450c59239a0f'
    
    builder_with_api = TradingDatasetBuilder()
    print("Cache status före API-anrop:")
    builder_with_api.list_cache()
    
    print("\nHämtar BTC-data (kommer använda cache om tillgängligt):")
    btc_data = builder_with_api.fetch_crypto_data("BTC/USD", outputsize=10)
    if btc_data is not None:
        print(f"✅ BTC-data: {len(btc_data)} rader")
        print(f"   Senaste pris: ${btc_data['close'].iloc[-1]:,.2f}")
    
    # Scenario 3: Cache management
    print("\n📋 SCENARIO 3: Cache Management")
    print("-" * 40)
    
    print("Aktuell cache:")
    builder_with_api.list_cache()
    
    print("\nCache-hanteringskommandon:")
    print("  --list-cache     : Lista alla cache-filer")
    print("  --clear-cache    : Rensa all cache")
    print("  --force-refresh  : Tvinga API-uppdatering")
    print("  --no-cache      : Inaktivera cache")
    
    # Scenario 4: Fallback när API är nere
    print("\n📋 SCENARIO 4: Fallback vid API-fel")
    print("-" * 40)
    
    print("När API är nere:")
    print("1. Försöker hämta från API")
    print("2. Vid fel, söker efter befintlig cache")
    print("3. Använder senaste cache som fallback")
    print("4. Varnar användaren om att data kan vara föråldrad")
    
    # Scenario 5: Performance-jämförelse
    print("\n📋 SCENARIO 5: Performance-jämförelse")
    print("-" * 40)
    
    print("Simulerar API vs Cache hastighet:")
    
    # Cache-hastighet
    start_time = time.time()
    cached_data = builder_with_api.fetch_crypto_data("BTC/USD", outputsize=100)
    cache_time = time.time() - start_time
    
    print(f"💾 Cache: {cache_time:.3f} sekunder")
    print(f"🌐 API: ~2-5 sekunder (när tillgänglig)")
    print(f"⚡ Hastighetsvinst: ~{5/cache_time:.0f}x snabbare")
    
    # Cache-fördelar
    print("\n🎯 FÖRDELAR MED CACHE-SYSTEMET:")
    print("✅ Snabbare utveckling (ingen väntan på API)")
    print("✅ Sparar API-anrop (kostar pengar)")
    print("✅ Funkar offline")
    print("✅ Automatisk fallback vid API-fel")
    print("✅ Intelligent åldershantering (24h TTL)")
    print("✅ Komprimerad lagring (mindre diskplats)")
    
    print("\n🔧 CACHE-FUNKTIONER:")
    print("📁 Automatisk kataloghantering")
    print("🔒 MD5-baserade filnamn (undviker konflikter)")
    print("⏰ Automatisk föråldring (24 timmar)")
    print("🗑️ Enkel cache-rensning")
    print("📊 Cache-statistik och övervakning")
    
    print("\n💡 ANVÄNDNING:")
    print("Normal körning:")
    print("  python dataset/build_trading_dataset.py")
    print("")
    print("Tvinga uppdatering:")
    print("  python dataset/build_trading_dataset.py --force-refresh")
    print("")
    print("Rensa cache:")
    print("  python dataset/build_trading_dataset.py --clear-cache")
    
    print("\n" + "=" * 60)
    print("🎉 Cache-system redo för produktion!")

if __name__ == "__main__":
    demo_cache_system()