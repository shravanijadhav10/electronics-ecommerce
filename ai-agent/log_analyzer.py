"""
Log Analysis with Pattern Matching and AI-powered insights
"""
import re
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from collections import Counter, defaultdict
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class LogEntry:
    """Parsed log entry"""
    timestamp: Optional[datetime]
    level: str
    message: str
    raw: str


@dataclass
class LogAnalysisResult:
    """Result of log analysis"""
    container_name: str
    total_lines: int
    error_count: int
    warning_count: int
    patterns_found: Dict[str, int]
    anomalies: List[Dict[str, Any]]
    health_score: float
    recommendations: List[str]
    trending_issues: List[Dict[str, Any]]


class LogAnalyzer:
    """Analyzes container logs for errors, patterns, and anomalies"""
    
    # Common log patterns
    TIMESTAMP_PATTERNS = [
        r'(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})',
        r'(\d{2}/\w{3}/\d{4}:\d{2}:\d{2}:\d{2})',
        r'(\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})',
    ]
    
    LEVEL_PATTERNS = {
        'error': r'\b(error|err|fatal|critical|crit)\b',
        'warning': r'\b(warn|warning)\b',
        'info': r'\b(info|notice)\b',
        'debug': r'\b(debug|trace)\b',
    }
    
    # Error patterns with severity weights
    ERROR_PATTERNS = {
        'connection_refused': (r'connection refused|ECONNREFUSED', 0.8),
        'timeout': (r'timeout|timed out|ETIMEDOUT', 0.7),
        'out_of_memory': (r'out of memory|OOM|cannot allocate|ENOMEM', 1.0),
        'disk_full': (r'no space left|disk full|ENOSPC', 0.9),
        'permission_denied': (r'permission denied|EACCES|EPERM', 0.6),
        'file_not_found': (r'no such file|ENOENT|not found', 0.5),
        'segfault': (r'segmentation fault|segfault|SIGSEGV', 1.0),
        'killed': (r'killed|SIGKILL|SIGTERM', 0.9),
        'panic': (r'panic|kernel panic', 1.0),
        'database_error': (r'database error|sql error|query failed|deadlock', 0.8),
        'auth_failure': (r'authentication failed|unauthorized|invalid token', 0.7),
        'rate_limit': (r'rate limit|too many requests|429', 0.5),
        'ssl_error': (r'ssl error|certificate|handshake failed', 0.7),
        'memory_leak': (r'memory leak|heap|growing memory', 0.8),
    }
    
    def __init__(self, error_patterns: Optional[List[str]] = None):
        """Initialize with optional custom error patterns"""
        self.custom_patterns = error_patterns or []
        self._pattern_history: Dict[str, List[Tuple[datetime, int]]] = defaultdict(list)
    
    def parse_log_line(self, line: str) -> LogEntry:
        """Parse a single log line"""
        timestamp = None
        level = 'unknown'
        
        # Try to extract timestamp
        for pattern in self.TIMESTAMP_PATTERNS:
            match = re.search(pattern, line)
            if match:
                try:
                    timestamp = datetime.fromisoformat(match.group(1).replace(' ', 'T'))
                except ValueError:
                    pass
                break
        
        # Detect log level
        line_lower = line.lower()
        for lvl, pattern in self.LEVEL_PATTERNS.items():
            if re.search(pattern, line_lower):
                level = lvl
                break
        
        return LogEntry(
            timestamp=timestamp,
            level=level,
            message=line,
            raw=line
        )
    
    def analyze_logs(
        self, 
        container_name: str, 
        logs: str,
        reference_history: Optional[Dict[str, int]] = None
    ) -> LogAnalysisResult:
        """Analyze container logs"""
        lines = logs.strip().split('\n') if logs else []
        total_lines = len(lines)
        
        if total_lines == 0:
            return LogAnalysisResult(
                container_name=container_name,
                total_lines=0,
                error_count=0,
                warning_count=0,
                patterns_found={},
                anomalies=[],
                health_score=100.0,
                recommendations=[],
                trending_issues=[]
            )
        
        # Parse all lines
        entries = [self.parse_log_line(line) for line in lines]
        
        # Count levels
        level_counts = Counter(e.level for e in entries)
        error_count = level_counts.get('error', 0)
        warning_count = level_counts.get('warning', 0)
        
        # Find pattern matches
        patterns_found: Dict[str, int] = {}
        anomalies: List[Dict[str, Any]] = []
        
        for pattern_name, (pattern, severity) in self.ERROR_PATTERNS.items():
            count = sum(1 for line in lines if re.search(pattern, line, re.IGNORECASE))
            if count > 0:
                patterns_found[pattern_name] = count
                
                # Check for anomaly (spike in pattern)
                if reference_history and pattern_name in reference_history:
                    historical_avg = reference_history[pattern_name]
                    if count > historical_avg * 2:  # 2x spike
                        anomalies.append({
                            'type': 'pattern_spike',
                            'pattern': pattern_name,
                            'current_count': count,
                            'historical_avg': historical_avg,
                            'severity': severity
                        })
        
        # Check custom patterns
        for custom_pattern in self.custom_patterns:
            try:
                count = sum(1 for line in lines if re.search(custom_pattern, line, re.IGNORECASE))
                if count > 0:
                    patterns_found[f'custom:{custom_pattern}'] = count
            except re.error:
                pass
        
        # Calculate health score
        health_score = self._calculate_health_score(
            total_lines, error_count, warning_count, patterns_found
        )
        
        # Generate recommendations
        recommendations = self._generate_recommendations(
            patterns_found, error_count, warning_count, anomalies
        )
        
        # Identify trending issues
        trending_issues = self._identify_trending_issues(
            container_name, patterns_found
        )
        
        return LogAnalysisResult(
            container_name=container_name,
            total_lines=total_lines,
            error_count=error_count,
            warning_count=warning_count,
            patterns_found=patterns_found,
            anomalies=anomalies,
            health_score=health_score,
            recommendations=recommendations,
            trending_issues=trending_issues
        )
    
    def _calculate_health_score(
        self,
        total_lines: int,
        error_count: int,
        warning_count: int,
        patterns_found: Dict[str, int]
    ) -> float:
        """Calculate health score (0-100)"""
        if total_lines == 0:
            return 100.0
        
        score = 100.0
        
        # Deduct for errors
        error_ratio = error_count / total_lines
        score -= min(error_ratio * 500, 40)  # Max 40 points off for errors
        
        # Deduct for warnings
        warning_ratio = warning_count / total_lines
        score -= min(warning_ratio * 200, 20)  # Max 20 points off for warnings
        
        # Deduct for critical patterns
        for pattern_name, count in patterns_found.items():
            if pattern_name in self.ERROR_PATTERNS:
                _, severity = self.ERROR_PATTERNS[pattern_name]
                score -= min(count * severity * 5, 20)
        
        return max(0.0, min(100.0, score))
    
    def _generate_recommendations(
        self,
        patterns_found: Dict[str, int],
        error_count: int,
        warning_count: int,
        anomalies: List[Dict]
    ) -> List[str]:
        """Generate actionable recommendations"""
        recommendations = []
        
        if 'out_of_memory' in patterns_found:
            recommendations.append(
                "OOM detected: Consider increasing container memory limits or optimizing application memory usage"
            )
        
        if 'connection_refused' in patterns_found:
            recommendations.append(
                "Connection issues detected: Check if dependent services are running and network configuration is correct"
            )
        
        if 'timeout' in patterns_found:
            recommendations.append(
                "Timeouts detected: Review timeout configurations and check for slow dependencies"
            )
        
        if 'database_error' in patterns_found:
            recommendations.append(
                "Database errors detected: Check database connectivity, credentials, and query performance"
            )
        
        if 'disk_full' in patterns_found:
            recommendations.append(
                "Disk space issues: Clean up logs, temporary files, or increase volume size"
            )
        
        if 'memory_leak' in patterns_found:
            recommendations.append(
                "Potential memory leak: Profile application memory usage and check for unreleased resources"
            )
        
        if error_count > 50:
            recommendations.append(
                f"High error rate ({error_count} errors): Review application logs for root cause"
            )
        
        for anomaly in anomalies:
            if anomaly['type'] == 'pattern_spike':
                recommendations.append(
                    f"Anomaly detected: '{anomaly['pattern']}' spiked to {anomaly['current_count']}x "
                    f"(historical avg: {anomaly['historical_avg']:.1f})"
                )
        
        return recommendations
    
    def _identify_trending_issues(
        self,
        container_name: str,
        patterns_found: Dict[str, int]
    ) -> List[Dict[str, Any]]:
        """Identify trending issues based on pattern history"""
        now = datetime.utcnow()
        trending = []
        
        for pattern, count in patterns_found.items():
            history = self._pattern_history[f"{container_name}:{pattern}"]
            history.append((now, count))
            
            # Keep only last hour of history
            history = [(t, c) for t, c in history if (now - t).total_seconds() < 3600]
            self._pattern_history[f"{container_name}:{pattern}"] = history
            
            if len(history) >= 3:
                # Check if trending up
                recent_avg = sum(c for _, c in history[-3:]) / 3
                older_avg = sum(c for _, c in history[:-3]) / max(1, len(history) - 3) if len(history) > 3 else 0
                
                if recent_avg > older_avg * 1.5 and recent_avg > 1:
                    trending.append({
                        'pattern': pattern,
                        'trend': 'increasing',
                        'recent_avg': recent_avg,
                        'older_avg': older_avg
                    })
        
        return trending
    
    def extract_error_context(self, logs: str, error_pattern: str, context_lines: int = 3) -> List[str]:
        """Extract error context for debugging"""
        lines = logs.split('\n')
        contexts = []
        
        for i, line in enumerate(lines):
            if re.search(error_pattern, line, re.IGNORECASE):
                start = max(0, i - context_lines)
                end = min(len(lines), i + context_lines + 1)
                context = '\n'.join(lines[start:end])
                contexts.append(context)
        
        return contexts[:5]  # Limit to 5 contexts
