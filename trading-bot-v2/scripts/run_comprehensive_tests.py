#!/usr/bin/env python3
"""
Comprehensive Test Runner for Paper Trading System.

Runs all test suites including unit tests, integration tests, and performance benchmarks.
Provides detailed reporting and test coverage analysis.
"""
from __future__ import annotations

import os
import sys
import subprocess
import time
import argparse
from pathlib import Path
from typing import Dict, List, Any

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))


class TestRunner:
    """Comprehensive test runner with reporting."""
    
    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self.results: Dict[str, Any] = {}
        self.start_time = time.time()
    
    def run_test_suite(self, suite_name: str, test_path: str, markers: str = None) -> Dict[str, Any]:
        """Run a specific test suite and return results."""
        print(f"\n🧪 Running {suite_name}...")
        
        cmd = ["python", "-m", "pytest", test_path]
        
        if markers:
            cmd.extend(["-m", markers])
        
        if self.verbose:
            cmd.append("-v")
        else:
            cmd.append("-q")
        
        # Add coverage and reporting options
        cmd.extend([
            "--tb=short",
            "--durations=10",
            "--strict-markers"
        ])
        
        start_time = time.time()
        
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                cwd=Path(__file__).parent.parent
            )
            
            duration = time.time() - start_time
            
            # Parse pytest output for test counts
            output_lines = result.stdout.split('\n')
            test_count = 0
            passed = 0
            failed = 0
            skipped = 0
            
            for line in output_lines:
                if "passed" in line or "failed" in line or "skipped" in line:
                    if " passed" in line:
                        try:
                            passed = int(line.split()[0])
                        except (ValueError, IndexError):
                            pass
                    if " failed" in line:
                        try:
                            failed = int(line.split()[0])
                        except (ValueError, IndexError):
                            pass
                    if " skipped" in line:
                        try:
                            skipped = int(line.split()[0])
                        except (ValueError, IndexError):
                            pass
            
            test_count = passed + failed + skipped
            
            suite_result = {
                'name': suite_name,
                'duration': duration,
                'return_code': result.returncode,
                'test_count': test_count,
                'passed': passed,
                'failed': failed,
                'skipped': skipped,
                'stdout': result.stdout,
                'stderr': result.stderr
            }
            
            if result.returncode == 0:
                print(f"✅ {suite_name}: {passed} passed, {skipped} skipped ({duration:.1f}s)")
            else:
                print(f"❌ {suite_name}: {failed} failed, {passed} passed, {skipped} skipped ({duration:.1f}s)")
                if self.verbose:
                    print(f"Error output:\n{result.stderr}")
            
            return suite_result
            
        except Exception as e:
            print(f"❌ {suite_name}: Error running tests - {e}")
            return {
                'name': suite_name,
                'duration': time.time() - start_time,
                'return_code': -1,
                'error': str(e),
                'test_count': 0,
                'passed': 0,
                'failed': 1,
                'skipped': 0
            }
    
    def run_all_tests(self, include_performance: bool = True, include_integration: bool = True) -> Dict[str, Any]:
        """Run all test suites."""
        print("🚀 Starting Comprehensive Test Suite")
        print("=" * 50)
        
        test_suites = []
        
        # Unit tests (existing)
        if Path("tests/test_enhanced_components.py").exists():
            test_suites.append(("Unit Tests", "tests/test_enhanced_components.py"))
        
        # Integration tests
        if include_integration:
            if Path("tests/integration/test_e2e_pipeline.py").exists():
                test_suites.append(("E2E Pipeline Tests", "tests/integration/test_e2e_pipeline.py"))
            
            if Path("tests/integration/test_enhanced_integration.py").exists():
                test_suites.append(("Enhanced Integration Tests", "tests/integration/test_enhanced_integration.py"))
        
        # Performance tests
        if include_performance:
            if Path("tests/performance/test_performance_benchmarks.py").exists():
                test_suites.append(("Performance Benchmarks", "tests/performance/test_performance_benchmarks.py"))
        
        # Run each test suite
        for suite_name, test_path in test_suites:
            self.results[suite_name] = self.run_test_suite(suite_name, test_path)
        
        # Generate summary
        return self.generate_summary()
    
    def generate_summary(self) -> Dict[str, Any]:
        """Generate comprehensive test summary."""
        total_duration = time.time() - self.start_time
        
        total_tests = sum(r.get('test_count', 0) for r in self.results.values())
        total_passed = sum(r.get('passed', 0) for r in self.results.values())
        total_failed = sum(r.get('failed', 0) for r in self.results.values())
        total_skipped = sum(r.get('skipped', 0) for r in self.results.values())
        
        failed_suites = [name for name, result in self.results.items() 
                        if result.get('return_code', 0) != 0]
        
        summary = {
            'total_duration': total_duration,
            'total_tests': total_tests,
            'total_passed': total_passed,
            'total_failed': total_failed,
            'total_skipped': total_skipped,
            'failed_suites': failed_suites,
            'suite_results': self.results,
            'success': len(failed_suites) == 0
        }
        
        # Print summary
        print("\n" + "=" * 50)
        print("📊 TEST SUMMARY")
        print("=" * 50)
        
        for suite_name, result in self.results.items():
            status = "✅" if result.get('return_code', 0) == 0 else "❌"
            duration = result.get('duration', 0)
            passed = result.get('passed', 0)
            failed = result.get('failed', 0)
            skipped = result.get('skipped', 0)
            
            print(f"{status} {suite_name}: {passed}P/{failed}F/{skipped}S ({duration:.1f}s)")
        
        print("-" * 50)
        print(f"📈 TOTALS: {total_passed} passed, {total_failed} failed, {total_skipped} skipped")
        print(f"⏱️  DURATION: {total_duration:.1f} seconds")
        
        if summary['success']:
            print("🎉 ALL TESTS PASSED!")
        else:
            print(f"💥 {len(failed_suites)} TEST SUITE(S) FAILED:")
            for suite in failed_suites:
                print(f"   - {suite}")
        
        return summary
    
    def run_specific_tests(self, test_patterns: List[str]) -> Dict[str, Any]:
        """Run specific tests matching patterns."""
        print(f"🎯 Running specific tests: {', '.join(test_patterns)}")
        
        for i, pattern in enumerate(test_patterns):
            suite_name = f"Specific Tests {i+1}"
            self.results[suite_name] = self.run_test_suite(suite_name, pattern)
        
        return self.generate_summary()
    
    def run_performance_only(self) -> Dict[str, Any]:
        """Run only performance benchmarks."""
        print("⚡ Running Performance Benchmarks Only")
        
        if Path("tests/performance/test_performance_benchmarks.py").exists():
            self.results["Performance Benchmarks"] = self.run_test_suite(
                "Performance Benchmarks", 
                "tests/performance/test_performance_benchmarks.py"
            )
        else:
            print("❌ Performance benchmark tests not found")
        
        return self.generate_summary()


def main():
    """Main test runner entry point."""
    parser = argparse.ArgumentParser(description="Comprehensive Paper Trading Test Runner")
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Verbose output"
    )
    
    parser.add_argument(
        "--performance-only",
        action="store_true",
        help="Run only performance benchmarks"
    )
    
    parser.add_argument(
        "--no-performance",
        action="store_true",
        help="Skip performance benchmarks"
    )
    
    parser.add_argument(
        "--no-integration",
        action="store_true",
        help="Skip integration tests"
    )
    
    parser.add_argument(
        "--specific",
        nargs="+",
        help="Run specific test files or patterns"
    )
    
    parser.add_argument(
        "--coverage",
        action="store_true",
        help="Generate coverage report (requires pytest-cov)"
    )
    
    args = parser.parse_args()
    
    # Change to the correct directory
    os.chdir(Path(__file__).parent.parent)
    
    runner = TestRunner(verbose=args.verbose)
    
    try:
        if args.specific:
            summary = runner.run_specific_tests(args.specific)
        elif args.performance_only:
            summary = runner.run_performance_only()
        else:
            summary = runner.run_all_tests(
                include_performance=not args.no_performance,
                include_integration=not args.no_integration
            )
        
        # Generate coverage report if requested
        if args.coverage:
            print("\n📊 Generating coverage report...")
            try:
                subprocess.run([
                    "python", "-m", "pytest", 
                    "--cov=.", 
                    "--cov-report=html",
                    "--cov-report=term-missing"
                ], check=True)
                print("✅ Coverage report generated in htmlcov/")
            except subprocess.CalledProcessError:
                print("❌ Coverage report generation failed")
        
        # Exit with appropriate code
        sys.exit(0 if summary['success'] else 1)
        
    except KeyboardInterrupt:
        print("\n⏹️  Test run interrupted by user")
        sys.exit(130)
    except Exception as e:
        print(f"\n💥 Test runner error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
