#!/usr/bin/env python3
"""
Integration example showing how to use the Alert System with the trading bot.
This demonstrates the integration points mentioned in the implementation plan.
"""

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from alerts import AlertManager, load_alert_config


class TradingBotIntegrationExample:
    """
    Example showing how to integrate the Alert System with the trading bot components.
    This demonstrates the integration points from the implementation plan.
    """
    
    def __init__(self):
        """Initialize with alert system."""
        try:
            # Load alert configuration
            config = load_alert_config()
            self.alert_manager = AlertManager(config['alerts'])
            print("✅ Alert system initialized successfully")
        except Exception as e:
            print(f"⚠️  Alert system initialization failed: {e}")
            self.alert_manager = None
    
    async def simulate_signal_processor_integration(self):
        """
        Simulate integration with SignalProcessor for trading signal alerts.
        This would be integrated into trading/signal_processor.py
        """
        print("\n📊 Simulating SignalProcessor Integration")
        print("-" * 50)
        
        if not self.alert_manager:
            print("⚠️  Alert manager not available")
            return
        
        # Simulate signal generation (this would come from actual SignalProcessor)
        signal_data = {
            'symbol': 'BTC/USD',
            'signal_type': 'LONG',
            'confidence': 0.85,  # High confidence signal
            'timestamp': datetime.now(timezone.utc),
            'price': 45000.50,
            'model_output': {
                'lstm_prediction': 0.78,
                'transformer_prediction': 0.82,
                'ensemble_confidence': 0.85,
                'risk_score': 0.15
            },
            'technical_indicators': {
                'rsi': 65.2,
                'macd': 120.5,
                'bollinger_position': 0.75,
                'volume_ratio': 1.25,
                'sma_20': 44800.0,
                'sma_50': 44200.0
            }
        }
        
        # Check if signal meets alert threshold
        confidence_threshold = 0.7  # From config
        if signal_data['confidence'] >= confidence_threshold:
            print(f"Signal confidence {signal_data['confidence']:.1%} exceeds threshold {confidence_threshold:.1%}")
            
            # Create and send signal alert
            signal_alert = self.alert_manager.create_signal_alert(
                signal_data, 
                correlation_id=f"SIG-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
            )
            
            print(f"Created alert: {signal_alert.title}")
            print(f"Priority: {signal_alert.priority.value}")
            
            # Send alert (would be async in real implementation)
            success = await self.alert_manager.send_alert(signal_alert)
            print(f"Alert sent: {'✅ Success' if success else '❌ Failed'}")
        else:
            print(f"Signal confidence {signal_data['confidence']:.1%} below threshold - no alert sent")
    
    async def simulate_portfolio_accounting_integration(self):
        """
        Simulate integration with PortfolioAccountant for performance alerts.
        This would be integrated into trading/paper_accounting.py
        """
        print("\n📈 Simulating PortfolioAccountant Integration")
        print("-" * 50)
        
        if not self.alert_manager:
            print("⚠️  Alert manager not available")
            return
        
        # Simulate daily performance metrics (this would come from actual PortfolioAccountant)
        performance_data = {
            'period': 'Daily',
            'total_pnl': 1250.75,
            'total_return': 2.45,
            'sharpe_ratio': 1.85,
            'sortino_ratio': 2.12,
            'win_rate': 68.5,
            'total_trades': 12,
            'winning_trades': 8,
            'losing_trades': 4,
            'avg_win': 312.50,
            'avg_loss': -156.25,
            'max_drawdown': -2.1,
            'volatility': 15.2,
            'best_trade': {
                'symbol': 'BTC/USD',
                'pnl': 450.25,
                'entry_price': 44500.00,
                'exit_price': 45200.00,
                'return_pct': 1.57,
                'duration_hours': 8
            },
            'worst_trade': {
                'symbol': 'ETH/USD',
                'pnl': -125.50,
                'entry_price': 2850.00,
                'exit_price': 2795.00,
                'return_pct': -1.93,
                'duration_hours': 4
            },
            'timestamp': datetime.now(timezone.utc)
        }
        
        # Check performance alert thresholds
        loss_threshold = -0.02  # -2% from config
        gain_threshold = 0.05   # 5% from config
        
        daily_return = performance_data['total_return'] / 100
        
        alert_triggered = False
        alert_reason = ""
        
        if daily_return <= loss_threshold:
            alert_triggered = True
            alert_reason = f"Daily loss {daily_return:.1%} exceeds threshold {loss_threshold:.1%}"
        elif daily_return >= gain_threshold:
            alert_triggered = True
            alert_reason = f"Daily gain {daily_return:.1%} exceeds threshold {gain_threshold:.1%}"
        
        if alert_triggered:
            print(f"Performance alert triggered: {alert_reason}")
            
            # Create and send performance alert
            perf_alert = self.alert_manager.create_performance_alert(
                performance_data,
                correlation_id=f"PERF-{datetime.now().strftime('%Y%m%d')}"
            )
            
            print(f"Created alert: {perf_alert.title}")
            print(f"Priority: {perf_alert.priority.value}")
            
            success = await self.alert_manager.send_alert(perf_alert)
            print(f"Alert sent: {'✅ Success' if success else '❌ Failed'}")
        else:
            print(f"Daily return {daily_return:.1%} within normal range - no alert triggered")
    
    async def simulate_health_checker_integration(self):
        """
        Simulate integration with HealthChecker for system error alerts.
        This would be integrated into utils/health/checks.py
        """
        print("\n🚨 Simulating HealthChecker Integration")
        print("-" * 50)
        
        if not self.alert_manager:
            print("⚠️  Alert manager not available")
            return
        
        # Simulate system error (this would come from actual HealthChecker)
        error_scenarios = [
            {
                'error_type': 'Database Connection Error',
                'severity': 'high',
                'message': 'Failed to connect to trading database after 3 retry attempts',
                'stack_trace': 'Traceback (most recent call last):\n  File "trading_bot.py", line 123, in connect_db\n    connection = sqlite3.connect(db_path)\nsqlite3.OperationalError: database is locked',
                'system_status': {
                    'cpu_usage': '45%',
                    'memory_usage': '78%',
                    'disk_space': '15GB free',
                    'active_connections': 3,
                    'last_successful_trade': '2024-01-15 14:30:00 UTC',
                    'database_status': 'ERROR',
                    'api_status': 'OK',
                    'model_status': 'OK'
                }
            },
            {
                'error_type': 'Model Inference Error',
                'severity': 'medium',
                'message': 'Model prediction failed - falling back to rule-based signals',
                'stack_trace': '',
                'system_status': {
                    'cpu_usage': '25%',
                    'memory_usage': '65%',
                    'disk_space': '15GB free',
                    'model_load_time': '2.5s',
                    'last_prediction': 'FAILED',
                    'fallback_active': True
                }
            }
        ]
        
        for i, error_data in enumerate(error_scenarios, 1):
            print(f"\nScenario {i}: {error_data['error_type']}")
            
            # Add timestamp and correlation ID
            error_data['timestamp'] = datetime.now(timezone.utc)
            error_data['correlation_id'] = f"ERR-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{i:03d}"
            
            # Create and send error alert
            error_alert = self.alert_manager.create_error_alert(
                error_data,
                correlation_id=error_data['correlation_id']
            )
            
            print(f"Created alert: {error_alert.title}")
            print(f"Severity: {error_data['severity']} -> Priority: {error_alert.priority.value}")
            
            success = await self.alert_manager.send_alert(error_alert)
            print(f"Alert sent: {'✅ Success' if success else '❌ Failed'}")
    
    async def simulate_scheduled_performance_summary(self):
        """
        Simulate scheduled daily/weekly performance summary.
        This would be integrated into a scheduler component.
        """
        print("\n📅 Simulating Scheduled Performance Summary")
        print("-" * 50)
        
        if not self.alert_manager:
            print("⚠️  Alert manager not available")
            return
        
        # Simulate weekly performance summary
        weekly_data = {
            'period': 'Weekly',
            'total_pnl': 3250.25,
            'total_return': 6.75,
            'sharpe_ratio': 2.15,
            'sortino_ratio': 2.85,
            'win_rate': 72.3,
            'total_trades': 47,
            'winning_trades': 34,
            'losing_trades': 13,
            'best_day_pnl': 850.50,
            'worst_day_pnl': -245.75,
            'avg_daily_return': 0.96,
            'max_drawdown': -3.2,
            'volatility': 12.8,
            'best_trade': {
                'symbol': 'BTC/USD',
                'pnl': 1250.75,
                'entry_price': 43500.00,
                'exit_price': 45800.00,
                'return_pct': 5.29,
                'duration_hours': 18
            },
            'worst_trade': {
                'symbol': 'ETH/USD',
                'pnl': -325.50,
                'entry_price': 2950.00,
                'exit_price': 2845.00,
                'return_pct': -3.56,
                'duration_hours': 12
            },
            'timestamp': datetime.now(timezone.utc)
        }
        
        print("Generating weekly performance summary...")
        
        # Create and send weekly summary
        weekly_alert = self.alert_manager.create_performance_alert(
            weekly_data,
            correlation_id=f"WEEKLY-{datetime.now().strftime('%Y-W%U')}"
        )
        
        print(f"Created alert: {weekly_alert.title}")
        print(f"Priority: {weekly_alert.priority.value}")
        
        success = await self.alert_manager.send_alert(weekly_alert)
        print(f"Weekly summary sent: {'✅ Success' if success else '❌ Failed'}")

    async def simulate_sms_integration(self):
        """
        Simulate SMS integration for critical alerts.
        This demonstrates how SMS alerts work alongside email alerts.
        """
        print("\n📱 Simulating SMS Integration")
        print("-" * 50)

        if not self.alert_manager:
            print("⚠️  Alert manager not available")
            return

        try:
            # Simulate critical system error that should trigger SMS
            print("🚨 Simulating critical system error...")
            error_data = {
                'error_type': 'Database Connection Failure',
                'severity': 'critical',
                'message': 'Trading database connection lost - all trading halted',
                'timestamp': datetime.now(timezone.utc),
                'system_status': {
                    'database': 'offline',
                    'trading': 'halted',
                    'risk_management': 'active'
                }
            }

            # Create critical error alert
            alert = self.alert_manager.create_error_alert(error_data)
            print(f"   📧 Alert created: {alert.title}")
            print(f"   🔥 Priority: {alert.priority.value}")

            # Send alert (would go to both email and SMS if configured)
            success = await self.alert_manager.send_alert(alert)
            if success:
                print("   ✅ Critical alert sent successfully")
                print("   📧 Email notification sent")
                if self.alert_manager.sms_service:
                    print("   📱 SMS notification sent")
                else:
                    print("   ⚠️  SMS service not configured")
            else:
                print("   ❌ Failed to send critical alert")

            # Simulate high-confidence trading signal
            print("\n📈 Simulating high-confidence trading signal...")
            signal_data = {
                'symbol': 'ETH/USD',
                'signal_type': 'SHORT',
                'confidence': 0.92,  # High confidence
                'price': 2450.75,
                'timestamp': datetime.now(timezone.utc),
                'model_output': {
                    'prediction': 2380.50,
                    'confidence_interval': [2350.00, 2410.00],
                    'risk_score': 0.15
                }
            }

            # Create signal alert
            alert = self.alert_manager.create_signal_alert(signal_data)
            print(f"   📧 Signal alert created: {alert.title}")
            print(f"   📊 Confidence: {signal_data['confidence']:.1%}")

            # Send alert
            success = await self.alert_manager.send_alert(alert)
            if success:
                print("   ✅ Signal alert sent successfully")
                if self.alert_manager.sms_service and alert.priority in ['high', 'critical']:
                    print("   📱 SMS notification sent (high confidence)")
                else:
                    print("   📧 Email notification sent only")
            else:
                print("   ❌ Failed to send signal alert")

        except Exception as e:
            print(f"❌ Error in SMS integration simulation: {e}")


async def main():
    """Run integration examples."""
    print("🔗 Trading Bot Alert System Integration Examples")
    print("=" * 60)
    
    # Initialize integration example
    integration = TradingBotIntegrationExample()
    
    # Run integration simulations
    await integration.simulate_signal_processor_integration()
    await integration.simulate_portfolio_accounting_integration()
    await integration.simulate_health_checker_integration()
    await integration.simulate_scheduled_performance_summary()
    await integration.simulate_sms_integration()

    print("\n🎉 Integration examples completed!")
    print("\n📝 Next Steps for Full Integration:")
    print("1. Add AlertManager to SignalProcessor constructor")
    print("2. Add alert triggers to PortfolioAccountant.update_portfolio_metrics()")
    print("3. Add alert triggers to HealthChecker.check_all()")
    print("4. Add scheduled performance summaries to TradingScheduler")
    print("5. Configure environment variables for email alerts")
    print("6. Configure environment variables for SMS alerts (optional)")
    print("7. Install Twilio package: pip install twilio")


if __name__ == "__main__":
    asyncio.run(main())
