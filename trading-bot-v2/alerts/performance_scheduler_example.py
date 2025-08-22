"""
Example demonstrating PerformanceScheduler integration with the trading bot.
This shows how to set up automated daily and weekly performance summaries.
"""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, Any

from alerts import AlertManager, PerformanceScheduler
from alerts.config_loader import load_alert_config
from trading.paper_accounting import PaperAccounting

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def main():
    """
    Example of integrating PerformanceScheduler with a trading bot.
    """
    print("🚀 Performance Scheduler Integration Example")
    print("=" * 50)
    
    try:
        # 1. Load alert configuration
        print("\n📋 Loading alert configuration...")
        alert_config = load_alert_config('config/alert_config.yaml')
        print(f"✅ Configuration loaded successfully")
        
        # 2. Initialize AlertManager
        print("\n📧 Initializing AlertManager...")
        alert_manager = AlertManager(alert_config['alerts'])
        print(f"✅ AlertManager initialized - Email: {alert_manager.email_service is not None}")
        
        # 3. Initialize PaperAccounting with alert integration
        print("\n💰 Initializing PaperAccounting...")
        portfolio_accountant = PaperAccounting(
            initial_capital=10000.0,
            alert_manager=alert_manager
        )
        print(f"✅ PaperAccounting initialized with ${portfolio_accountant.initial_capital:,.2f}")
        
        # 4. Create and configure PerformanceScheduler
        print("\n⏰ Creating PerformanceScheduler...")
        performance_scheduler = PerformanceScheduler(
            alert_manager=alert_manager,
            portfolio_accountant=portfolio_accountant
        )
        
        # Display scheduler configuration
        status = performance_scheduler.get_scheduler_status()
        print(f"✅ PerformanceScheduler created:")
        print(f"   - Enabled: {status['enabled']}")
        print(f"   - Daily summary time: {status['daily_summary_time']}")
        print(f"   - Weekly summary day: {status['weekly_summary_day']}")
        print(f"   - APScheduler available: {status['apscheduler_available']}")
        
        # 5. Start the scheduler
        print("\n🎯 Starting performance scheduler...")
        scheduler_started = await performance_scheduler.start_scheduler()
        
        if scheduler_started:
            print("✅ Performance scheduler started successfully")
            print("   - Daily summaries will be sent at configured time")
            print("   - Weekly summaries will be sent on configured day")
        else:
            print("❌ Failed to start performance scheduler")
            return
        
        # 6. Demonstrate manual summary triggers
        print("\n🧪 Testing manual summary triggers...")
        
        # Test daily summary
        print("   Testing daily summary...")
        daily_result = await performance_scheduler.send_manual_summary('daily')
        print(f"   Daily summary result: {'✅ Success' if daily_result else '❌ Failed'}")
        
        # Test weekly summary
        print("   Testing weekly summary...")
        weekly_result = await performance_scheduler.send_manual_summary('weekly')
        print(f"   Weekly summary result: {'✅ Success' if weekly_result else '❌ Failed'}")
        
        # 7. Show scheduler status
        print("\n📊 Current scheduler status:")
        current_status = performance_scheduler.get_scheduler_status()
        for key, value in current_status.items():
            print(f"   - {key}: {value}")
        
        # 8. Simulate some trading activity (optional)
        print("\n💹 Simulating trading activity...")
        
        # Add some mock trades to demonstrate performance tracking
        from trading.paper_accounting import TradeRecord
        
        # Mock trade 1 - Profitable
        trade1 = TradeRecord(
            symbol="BTCUSD",
            side="BUY",
            quantity=0.1,
            price=50000.0,
            pnl=100.0,
            timestamp=datetime.now(timezone.utc),
            signal_type="LONG"
        )
        portfolio_accountant.trade_history.append(trade1)

        # Mock trade 2 - Loss
        trade2 = TradeRecord(
            symbol="ETHUSD",
            side="SELL",
            quantity=1.0,
            price=3000.0,
            pnl=-50.0,
            timestamp=datetime.now(timezone.utc),
            signal_type="SHORT"
        )
        portfolio_accountant.trade_history.append(trade2)
        
        print(f"   Added {len(portfolio_accountant.trade_history)} mock trades")
        
        # Test summaries with trade data
        print("\n📈 Testing summaries with trade data...")
        daily_with_data = await performance_scheduler.send_manual_summary('daily')
        print(f"   Daily summary with data: {'✅ Success' if daily_with_data else '❌ Failed'}")
        
        # 9. Demonstrate configuration customization
        print("\n⚙️  Demonstrating custom configuration...")
        
        custom_config = {
            'enabled': True,
            'daily_summary_time': '12:00',  # Noon UTC
            'weekly_summary_day': 'friday'  # Friday summaries
        }
        
        custom_scheduler = PerformanceScheduler(
            alert_manager=alert_manager,
            portfolio_accountant=portfolio_accountant,
            config=custom_config
        )
        
        custom_status = custom_scheduler.get_scheduler_status()
        print(f"   Custom scheduler configuration:")
        print(f"   - Daily time: {custom_status['daily_summary_time']}")
        print(f"   - Weekly day: {custom_status['weekly_summary_day']}")
        
        # 10. Wait a bit to show scheduler is running
        print("\n⏳ Scheduler running... (waiting 5 seconds)")
        await asyncio.sleep(5)
        
        print("\n🛑 Stopping scheduler...")
        stop_result = await performance_scheduler.stop_scheduler()
        print(f"   Scheduler stopped: {'✅ Success' if stop_result else '❌ Failed'}")
        
    except Exception as e:
        logger.error(f"Error in performance scheduler example: {e}")
        print(f"❌ Error: {e}")
        return
    
    print("\n🎉 Performance Scheduler Example Completed!")
    print("\n📝 Integration Summary:")
    print("1. ✅ AlertManager initialized with email/SMS services")
    print("2. ✅ PortfolioAccountant integrated with alert triggers")
    print("3. ✅ PerformanceScheduler created and configured")
    print("4. ✅ Automated scheduling started successfully")
    print("5. ✅ Manual summary triggers tested")
    print("6. ✅ Custom configuration demonstrated")
    print("7. ✅ Graceful shutdown completed")
    
    print("\n🚀 Next Steps for Production:")
    print("1. Configure email credentials in environment variables")
    print("2. Set appropriate summary times for your timezone")
    print("3. Integrate with your main trading bot loop")
    print("4. Monitor scheduler logs for any issues")
    print("5. Test with real trading data")


async def demonstrate_error_handling():
    """
    Demonstrate error handling scenarios.
    """
    print("\n🔧 Error Handling Demonstration")
    print("=" * 40)
    
    # Test with invalid configuration
    try:
        invalid_config = {
            'enabled': True,
            'daily_summary_time': 'invalid_time',
            'weekly_summary_day': 'invalid_day'
        }
        
        # This should handle invalid time gracefully
        mock_alert_manager = type('MockAlertManager', (), {
            'config': {'performance_alerts': invalid_config},
            'send_alert': lambda x: True
        })()
        
        mock_accountant = type('MockAccountant', (), {
            'get_performance_summary': lambda: {},
            'trade_history': []
        })()
        
        scheduler = PerformanceScheduler(mock_alert_manager, mock_accountant)
        print(f"✅ Invalid time handled gracefully - using defaults")
        print(f"   Daily time: {scheduler.daily_hour:02d}:{scheduler.daily_minute:02d}")
        
    except Exception as e:
        print(f"❌ Error handling failed: {e}")


if __name__ == '__main__':
    # Run the main example
    asyncio.run(main())
    
    # Run error handling demonstration
    asyncio.run(demonstrate_error_handling())
