"""
Predictive Failure Detection using Statistical Analysis
"""
import numpy as np
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import logging
from metrics_store import ContainerMetric

logger = logging.getLogger(__name__)


@dataclass
class Prediction:
    """Failure prediction result"""
    container_name: str
    prediction_type: str
    confidence: float
    predicted_time: Optional[datetime]
    current_value: float
    threshold: float
    trend: str
    details: Dict[str, Any]


class FailurePredictor:
    """Predicts potential failures using statistical analysis"""
    
    def __init__(
        self,
        anomaly_threshold: float = 2.5,
        trend_samples: int = 20,
        prediction_window_minutes: int = 30
    ):
        self.anomaly_threshold = anomaly_threshold
        self.trend_samples = trend_samples
        self.prediction_window_minutes = prediction_window_minutes
    
    def analyze(
        self,
        container_name: str,
        metrics: List[ContainerMetric],
        thresholds: Dict[str, float]
    ) -> List[Prediction]:
        """Analyze metrics and generate predictions"""
        if len(metrics) < self.trend_samples:
            logger.debug(f"Not enough samples for {container_name}: {len(metrics)}/{self.trend_samples}")
            return []
        
        predictions = []
        
        # Analyze CPU
        cpu_prediction = self._analyze_metric(
            container_name=container_name,
            metric_name='cpu',
            values=[m.cpu_percent for m in metrics],
            timestamps=[m.timestamp for m in metrics],
            threshold=thresholds.get('cpu', 85.0)
        )
        if cpu_prediction:
            predictions.append(cpu_prediction)
        
        # Analyze Memory
        memory_prediction = self._analyze_metric(
            container_name=container_name,
            metric_name='memory',
            values=[m.memory_percent for m in metrics],
            timestamps=[m.timestamp for m in metrics],
            threshold=thresholds.get('memory', 90.0)
        )
        if memory_prediction:
            predictions.append(memory_prediction)
        
        # Analyze memory growth (leak detection)
        leak_prediction = self._detect_memory_leak(
            container_name=container_name,
            memory_values=[m.memory_usage_mb for m in metrics],
            timestamps=[m.timestamp for m in metrics]
        )
        if leak_prediction:
            predictions.append(leak_prediction)
        
        # Analyze restart frequency
        restart_prediction = self._analyze_stability(
            container_name=container_name,
            statuses=[m.status for m in metrics],
            health_statuses=[m.health_status for m in metrics],
            timestamps=[m.timestamp for m in metrics]
        )
        if restart_prediction:
            predictions.append(restart_prediction)
        
        return predictions
    
    def _analyze_metric(
        self,
        container_name: str,
        metric_name: str,
        values: List[float],
        timestamps: List[datetime],
        threshold: float
    ) -> Optional[Prediction]:
        """Analyze a single metric for threshold breach prediction"""
        if len(values) < 5:
            return None
        
        values_arr = np.array(values)
        current = values_arr[-1]
        
        # Calculate statistics
        mean = np.mean(values_arr)
        std = np.std(values_arr)
        
        # Check for anomaly
        if std > 0:
            z_score = (current - mean) / std
            is_anomaly = abs(z_score) > self.anomaly_threshold
        else:
            z_score = 0
            is_anomaly = False
        
        # Calculate trend using linear regression
        x = np.arange(len(values))
        slope, intercept = np.polyfit(x, values_arr, 1)
        
        # Determine trend direction
        if slope > 0.1:
            trend = 'increasing'
        elif slope < -0.1:
            trend = 'decreasing'
        else:
            trend = 'stable'
        
        # Predict time to threshold breach
        predicted_time = None
        confidence = 0.0
        
        if trend == 'increasing' and current < threshold:
            # Estimate when threshold will be reached
            samples_to_threshold = (threshold - current) / max(slope, 0.001)
            
            if samples_to_threshold > 0 and samples_to_threshold < 1000:
                # Estimate time based on sample interval
                if len(timestamps) >= 2:
                    avg_interval = (timestamps[-1] - timestamps[0]).total_seconds() / len(timestamps)
                    seconds_to_threshold = samples_to_threshold * avg_interval
                    
                    if seconds_to_threshold < self.prediction_window_minutes * 60:
                        predicted_time = datetime.utcnow() + timedelta(seconds=seconds_to_threshold)
                        
                        # Calculate confidence based on trend consistency
                        recent_slope, _ = np.polyfit(x[-10:], values_arr[-10:], 1) if len(values) >= 10 else (slope, 0)
                        slope_consistency = 1 - min(1, abs(slope - recent_slope) / max(abs(slope), 0.001))
                        
                        # Higher confidence if current is closer to threshold
                        proximity = current / threshold
                        
                        confidence = min(0.95, (slope_consistency * 0.5 + proximity * 0.5))
        
        # Generate prediction if concerning
        if predicted_time and confidence > 0.3:
            return Prediction(
                container_name=container_name,
                prediction_type=f'{metric_name}_threshold_breach',
                confidence=confidence,
                predicted_time=predicted_time,
                current_value=current,
                threshold=threshold,
                trend=trend,
                details={
                    'mean': float(mean),
                    'std': float(std),
                    'slope': float(slope),
                    'z_score': float(z_score),
                    'is_anomaly': is_anomaly,
                    'samples_analyzed': len(values)
                }
            )
        
        # Alert on current anomaly even without prediction
        if is_anomaly and current > threshold * 0.8:
            return Prediction(
                container_name=container_name,
                prediction_type=f'{metric_name}_anomaly',
                confidence=min(0.9, abs(z_score) / 5),
                predicted_time=None,
                current_value=current,
                threshold=threshold,
                trend=trend,
                details={
                    'mean': float(mean),
                    'std': float(std),
                    'z_score': float(z_score),
                    'is_anomaly': True
                }
            )
        
        return None
    
    def _detect_memory_leak(
        self,
        container_name: str,
        memory_values: List[float],
        timestamps: List[datetime]
    ) -> Optional[Prediction]:
        """Detect potential memory leaks"""
        if len(memory_values) < self.trend_samples:
            return None
        
        values_arr = np.array(memory_values)
        
        # Calculate trend
        x = np.arange(len(values_arr))
        slope, intercept = np.polyfit(x, values_arr, 1)
        
        # Memory should be relatively stable; consistent growth indicates leak
        if slope <= 0:
            return None
        
        # Calculate R-squared to see how consistent the growth is
        y_pred = slope * x + intercept
        ss_res = np.sum((values_arr - y_pred) ** 2)
        ss_tot = np.sum((values_arr - np.mean(values_arr)) ** 2)
        r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0
        
        # Growth rate per hour
        if len(timestamps) >= 2:
            time_span_hours = (timestamps[-1] - timestamps[0]).total_seconds() / 3600
            growth_rate_per_hour = (slope * len(values_arr)) / max(time_span_hours, 0.001)
        else:
            growth_rate_per_hour = 0
        
        # Consistent upward trend with high R-squared suggests leak
        if r_squared > 0.7 and growth_rate_per_hour > 10:  # >10MB/hour growth
            confidence = min(0.9, r_squared * (growth_rate_per_hour / 100))
            
            return Prediction(
                container_name=container_name,
                prediction_type='memory_leak',
                confidence=confidence,
                predicted_time=None,
                current_value=memory_values[-1],
                threshold=0,  # No specific threshold
                trend='increasing',
                details={
                    'growth_rate_mb_per_hour': float(growth_rate_per_hour),
                    'r_squared': float(r_squared),
                    'slope': float(slope),
                    'initial_memory_mb': float(memory_values[0]),
                    'current_memory_mb': float(memory_values[-1])
                }
            )
        
        return None
    
    def _analyze_stability(
        self,
        container_name: str,
        statuses: List[str],
        health_statuses: List[Optional[str]],
        timestamps: List[datetime]
    ) -> Optional[Prediction]:
        """Analyze container stability based on status changes"""
        if len(statuses) < 5:
            return None
        
        # Count status changes
        status_changes = sum(1 for i in range(1, len(statuses)) if statuses[i] != statuses[i-1])
        
        # Count unhealthy periods
        unhealthy_count = sum(1 for h in health_statuses if h and h.lower() == 'unhealthy')
        
        # Calculate instability score
        instability = (status_changes / len(statuses)) + (unhealthy_count / len(health_statuses) if health_statuses else 0)
        
        if instability > 0.2:  # More than 20% instability
            return Prediction(
                container_name=container_name,
                prediction_type='stability_warning',
                confidence=min(0.9, instability),
                predicted_time=None,
                current_value=instability * 100,
                threshold=20,
                trend='unstable',
                details={
                    'status_changes': status_changes,
                    'unhealthy_count': unhealthy_count,
                    'total_samples': len(statuses),
                    'instability_percent': float(instability * 100)
                }
            )
        
        return None
    
    def calculate_overall_risk(self, predictions: List[Prediction]) -> Dict[str, Any]:
        """Calculate overall risk assessment"""
        if not predictions:
            return {
                'risk_level': 'low',
                'risk_score': 0.0,
                'summary': 'No immediate risks detected'
            }
        
        # Weight predictions by type
        weights = {
            'memory_leak': 1.0,
            'cpu_threshold_breach': 0.9,
            'memory_threshold_breach': 0.9,
            'stability_warning': 0.8,
            'cpu_anomaly': 0.6,
            'memory_anomaly': 0.6,
        }
        
        total_risk = 0.0
        for pred in predictions:
            weight = weights.get(pred.prediction_type, 0.5)
            total_risk += pred.confidence * weight
        
        # Normalize
        risk_score = min(1.0, total_risk / len(predictions))
        
        if risk_score > 0.7:
            risk_level = 'critical'
        elif risk_score > 0.4:
            risk_level = 'high'
        elif risk_score > 0.2:
            risk_level = 'medium'
        else:
            risk_level = 'low'
        
        return {
            'risk_level': risk_level,
            'risk_score': float(risk_score),
            'prediction_count': len(predictions),
            'summary': f"{len(predictions)} potential issues detected with {risk_level} overall risk"
        }
