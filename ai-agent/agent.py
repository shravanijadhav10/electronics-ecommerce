"""
AI Container Monitoring Agent - Main Entry Point
"""
import asyncio
import signal
import sys
from datetime import datetime, timedelta
from typing import Dict, Optional
import logging
import docker
from docker.models.containers import Container
import aiohttp

from config import load_config, AgentConfig, ContainerConfig
from metrics_store import MetricsStore, ContainerMetric, LogEvent, Alert
from alerting import AlertManager
from log_analyzer import LogAnalyzer
from predictor import FailurePredictor, Prediction

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler('/data/agent.log')
    ]
)
logger = logging.getLogger(__name__)


class ContainerMonitorAgent:
    """Main monitoring agent that orchestrates all monitoring activities"""
    
    def __init__(self, config: AgentConfig):
        self.config = config
        self.docker_client = docker.DockerClient(base_url=config.docker_socket)
        self.metrics_store = MetricsStore(config.metrics_db_path)
        self.alert_manager = AlertManager(config.alerts)
        self.log_analyzer = LogAnalyzer(config.error_patterns)
        self.predictor = FailurePredictor(
            anomaly_threshold=config.anomaly_threshold,
            trend_samples=config.trend_samples,
            prediction_window_minutes=config.prediction_window_minutes
        )
        
        # Container state tracking
        self._container_states: Dict[str, dict] = {}
        self._restart_timestamps: Dict[str, list] = {}
        self._running = False
        
        # Track last analysis times
        self._last_log_analysis: Dict[str, datetime] = {}
        self._last_prediction: Dict[str, datetime] = {}
    
    async def start(self):
        """Start the monitoring agent"""
        logger.info("Starting AI Container Monitoring Agent")
        self._running = True
        
        # Send startup notification
        await self.alert_manager.send_alert(
            title="Container Monitor Started",
            message="AI Container Monitoring Agent has started successfully.",
            severity="info",
            details={"monitored_containers": len(self.config.containers)}
        )
        
        # Start all monitoring tasks
        await asyncio.gather(
            self._health_check_loop(),
            self._metrics_collection_loop(),
            self._log_analysis_loop(),
            self._prediction_loop(),
            self._cleanup_loop(),
            self._daily_report_loop()
        )
    
    async def stop(self):
        """Stop the monitoring agent"""
        logger.info("Stopping AI Container Monitoring Agent")
        self._running = False
        
        await self.alert_manager.send_alert(
            title="Container Monitor Stopped",
            message="AI Container Monitoring Agent is shutting down.",
            severity="warning"
        )
    
    def _get_container(self, name: str) -> Optional[Container]:
        """Get container by name"""
        try:
            containers = self.docker_client.containers.list(all=True, filters={'name': name})
            for container in containers:
                if container.name == name or name in container.name:
                    return container
            return None
        except Exception as e:
            logger.error(f"Error getting container {name}: {e}")
            return None
    
    def _get_container_config(self, name: str) -> Optional[ContainerConfig]:
        """Get container configuration"""
        for config in self.config.containers:
            if config.name in name or name in config.name:
                return config
        return None
    
    async def _health_check_loop(self):
        """Main health check loop"""
        while self._running:
            try:
                for container_config in self.config.containers:
                    await self._check_container_health(container_config)
            except Exception as e:
                logger.error(f"Error in health check loop: {e}")
            
            await asyncio.sleep(self.config.health_check_interval)
    
    async def _check_container_health(self, container_config: ContainerConfig):
        """Check health of a single container"""
        container = self._get_container(container_config.name)
        
        if container is None:
            logger.warning(f"Container not found: {container_config.name}")
            await self._handle_container_down(container_config, "not_found")
            return
        
        container.reload()
        status = container.status
        
        # Track state change
        prev_state = self._container_states.get(container_config.name, {})
        current_state = {
            'status': status,
            'timestamp': datetime.utcnow()
        }
        
        # Check if container is running
        if status != 'running':
            logger.warning(f"Container {container_config.name} is {status}")
            await self._handle_container_down(container_config, status)
            self._container_states[container_config.name] = current_state
            return
        
        # Check health endpoint if configured
        if container_config.health_endpoint:
            is_healthy = await self._check_health_endpoint(container_config.health_endpoint)
            current_state['health_check'] = is_healthy
            
            if not is_healthy:
                logger.warning(f"Health check failed for {container_config.name}")
                await self._handle_health_check_failure(container_config)
        
        # Check if container recovered
        if prev_state.get('status') != 'running' and status == 'running':
            downtime = (datetime.utcnow() - prev_state.get('timestamp', datetime.utcnow())).seconds
            await self.alert_manager.send_recovery_notification(
                container_config.name,
                prev_state.get('status', 'unknown'),
                downtime
            )
        
        self._container_states[container_config.name] = current_state
    
    async def _check_health_endpoint(self, url: str) -> bool:
        """Check health endpoint"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as response:
                    return response.status == 200
        except Exception:
            return False
    
    async def _handle_container_down(self, container_config: ContainerConfig, reason: str):
        """Handle container that is down"""
        # Check restart history
        restart_count = self.metrics_store.get_restart_count(
            container_config.name,
            minutes=container_config.restart_cooldown_seconds // 60 + 1
        )
        
        if restart_count >= container_config.max_restart_attempts:
            # Too many restarts, alert and don't restart
            await self.alert_manager.send_alert(
                title=f"Container Failed: {container_config.name}",
                message=f"Container has failed {restart_count} times. Manual intervention required.",
                severity="critical",
                container_name=container_config.name,
                details={
                    "reason": reason,
                    "restart_attempts": restart_count,
                    "max_attempts": container_config.max_restart_attempts
                }
            )
            return
        
        # Attempt restart
        await self._restart_container(container_config, reason)
    
    async def _handle_health_check_failure(self, container_config: ContainerConfig):
        """Handle health check failure"""
        # Send warning alert
        await self.alert_manager.send_alert(
            title=f"Health Check Failed: {container_config.name}",
            message=f"Health endpoint {container_config.health_endpoint} is not responding.",
            severity="warning",
            container_name=container_config.name
        )
    
    async def _restart_container(self, container_config: ContainerConfig, reason: str):
        """Restart a container"""
        logger.info(f"Attempting to restart container: {container_config.name}")
        
        try:
            container = self._get_container(container_config.name)
            if container:
                container.restart(timeout=30)
                
                self.metrics_store.record_restart(
                    container_config.name,
                    reason,
                    success=True
                )
                
                await self.alert_manager.send_alert(
                    title=f"Container Restarted: {container_config.name}",
                    message=f"Container was automatically restarted due to: {reason}",
                    severity="warning",
                    container_name=container_config.name
                )
                
                logger.info(f"Successfully restarted container: {container_config.name}")
            else:
                raise Exception("Container not found")
                
        except Exception as e:
            logger.error(f"Failed to restart container {container_config.name}: {e}")
            
            self.metrics_store.record_restart(
                container_config.name,
                reason,
                success=False,
                error_message=str(e)
            )
            
            await self.alert_manager.send_alert(
                title=f"Restart Failed: {container_config.name}",
                message=f"Failed to restart container: {str(e)}",
                severity="critical",
                container_name=container_config.name
            )
    
    async def _metrics_collection_loop(self):
        """Collect container metrics"""
        while self._running:
            try:
                for container_config in self.config.containers:
                    await self._collect_container_metrics(container_config)
            except Exception as e:
                logger.error(f"Error in metrics collection: {e}")
            
            await asyncio.sleep(self.config.metrics_collection_interval)
    
    async def _collect_container_metrics(self, container_config: ContainerConfig):
        """Collect metrics for a single container"""
        container = self._get_container(container_config.name)
        if not container or container.status != 'running':
            return
        
        try:
            stats = container.stats(stream=False)
            
            # Calculate CPU percentage
            cpu_delta = stats['cpu_stats']['cpu_usage']['total_usage'] - \
                       stats['precpu_stats']['cpu_usage']['total_usage']
            system_delta = stats['cpu_stats']['system_cpu_usage'] - \
                          stats['precpu_stats']['system_cpu_usage']
            cpu_percent = (cpu_delta / system_delta) * 100 if system_delta > 0 else 0
            
            # Calculate memory
            memory_usage = stats['memory_stats'].get('usage', 0)
            memory_limit = stats['memory_stats'].get('limit', 1)
            memory_percent = (memory_usage / memory_limit) * 100
            memory_usage_mb = memory_usage / (1024 * 1024)
            
            # Network stats
            networks = stats.get('networks', {})
            network_rx = sum(n.get('rx_bytes', 0) for n in networks.values())
            network_tx = sum(n.get('tx_bytes', 0) for n in networks.values())
            
            # Block I/O
            blkio = stats.get('blkio_stats', {}).get('io_service_bytes_recursive', []) or []
            block_read = sum(item.get('value', 0) for item in blkio if item.get('op') == 'Read')
            block_write = sum(item.get('value', 0) for item in blkio if item.get('op') == 'Write')
            
            # Get health status
            container.reload()
            health_status = container.attrs.get('State', {}).get('Health', {}).get('Status')
            
            metric = ContainerMetric(
                container_name=container_config.name,
                timestamp=datetime.utcnow(),
                cpu_percent=cpu_percent,
                memory_percent=memory_percent,
                memory_usage_mb=memory_usage_mb,
                network_rx_bytes=network_rx,
                network_tx_bytes=network_tx,
                block_read_bytes=block_read,
                block_write_bytes=block_write,
                status=container.status,
                health_status=health_status
            )
            
            self.metrics_store.store_metric(metric)
            
            # Check thresholds
            if memory_percent > container_config.memory_threshold_percent:
                await self.alert_manager.send_alert(
                    title=f"High Memory Usage: {container_config.name}",
                    message=f"Memory usage at {memory_percent:.1f}% (threshold: {container_config.memory_threshold_percent}%)",
                    severity="warning",
                    container_name=container_config.name,
                    details={"memory_percent": memory_percent, "memory_mb": memory_usage_mb}
                )
            
            if cpu_percent > container_config.cpu_threshold_percent:
                await self.alert_manager.send_alert(
                    title=f"High CPU Usage: {container_config.name}",
                    message=f"CPU usage at {cpu_percent:.1f}% (threshold: {container_config.cpu_threshold_percent}%)",
                    severity="warning",
                    container_name=container_config.name,
                    details={"cpu_percent": cpu_percent}
                )
                
        except Exception as e:
            logger.error(f"Error collecting metrics for {container_config.name}: {e}")
    
    async def _log_analysis_loop(self):
        """Analyze container logs periodically"""
        while self._running:
            try:
                for container_config in self.config.containers:
                    # Rate limit log analysis
                    last_analysis = self._last_log_analysis.get(container_config.name)
                    if last_analysis and (datetime.utcnow() - last_analysis).seconds < self.config.log_analysis_interval:
                        continue
                    
                    await self._analyze_container_logs(container_config)
                    self._last_log_analysis[container_config.name] = datetime.utcnow()
                    
            except Exception as e:
                logger.error(f"Error in log analysis loop: {e}")
            
            await asyncio.sleep(self.config.log_analysis_interval)
    
    async def _analyze_container_logs(self, container_config: ContainerConfig):
        """Analyze logs for a single container"""
        container = self._get_container(container_config.name)
        if not container:
            return
        
        try:
            logs = container.logs(
                tail=self.config.log_lines_to_analyze,
                timestamps=True
            ).decode('utf-8', errors='ignore')
            
            result = self.log_analyzer.analyze_logs(container_config.name, logs)
            
            # Store significant log events
            for pattern, count in result.patterns_found.items():
                if count > 0:
                    self.metrics_store.store_log_event(LogEvent(
                        container_name=container_config.name,
                        timestamp=datetime.utcnow(),
                        level='error' if 'error' in pattern.lower() else 'warning',
                        message=f"Pattern '{pattern}' found {count} times",
                        pattern_matched=pattern
                    ))
            
            # Alert on low health score
            if result.health_score < 50:
                await self.alert_manager.send_alert(
                    title=f"Low Log Health Score: {container_config.name}",
                    message=f"Log health score is {result.health_score:.1f}/100",
                    severity="warning" if result.health_score >= 30 else "critical",
                    container_name=container_config.name,
                    details={
                        "health_score": result.health_score,
                        "error_count": result.error_count,
                        "patterns_found": len(result.patterns_found)
                    }
                )
            
            # Alert on recommendations
            for recommendation in result.recommendations:
                logger.info(f"Recommendation for {container_config.name}: {recommendation}")
                
        except Exception as e:
            logger.error(f"Error analyzing logs for {container_config.name}: {e}")
    
    async def _prediction_loop(self):
        """Generate failure predictions"""
        while self._running:
            try:
                for container_config in self.config.containers:
                    # Rate limit predictions
                    last_prediction = self._last_prediction.get(container_config.name)
                    if last_prediction and (datetime.utcnow() - last_prediction).seconds < self.config.prediction_interval:
                        continue
                    
                    await self._generate_predictions(container_config)
                    self._last_prediction[container_config.name] = datetime.utcnow()
                    
            except Exception as e:
                logger.error(f"Error in prediction loop: {e}")
            
            await asyncio.sleep(self.config.prediction_interval)
    
    async def _generate_predictions(self, container_config: ContainerConfig):
        """Generate predictions for a container"""
        metrics = self.metrics_store.get_metrics_history(container_config.name, hours=1)
        
        if len(metrics) < self.config.trend_samples:
            return
        
        thresholds = {
            'cpu': container_config.cpu_threshold_percent,
            'memory': container_config.memory_threshold_percent
        }
        
        predictions = self.predictor.analyze(container_config.name, metrics, thresholds)
        
        for prediction in predictions:
            # Store prediction
            self.metrics_store.store_prediction(
                container_config.name,
                prediction.prediction_type,
                prediction.confidence,
                prediction.predicted_time,
                prediction.details
            )
            
            # Alert on high confidence predictions
            if prediction.confidence > 0.6:
                severity = "critical" if prediction.confidence > 0.8 else "warning"
                
                time_str = ""
                if prediction.predicted_time:
                    minutes = (prediction.predicted_time - datetime.utcnow()).seconds // 60
                    time_str = f" in approximately {minutes} minutes"
                
                await self.alert_manager.send_alert(
                    title=f"Predicted Issue: {prediction.prediction_type}",
                    message=f"Potential {prediction.prediction_type} detected{time_str}. "
                           f"Current value: {prediction.current_value:.1f}, Threshold: {prediction.threshold}",
                    severity=severity,
                    container_name=container_config.name,
                    details={
                        "confidence": f"{prediction.confidence * 100:.1f}%",
                        "trend": prediction.trend,
                        **prediction.details
                    }
                )
        
        # Calculate and log overall risk
        risk = self.predictor.calculate_overall_risk(predictions)
        if risk['risk_level'] in ['high', 'critical']:
            logger.warning(f"Risk assessment for {container_config.name}: {risk}")
    
    async def _cleanup_loop(self):
        """Periodic cleanup of old data"""
        while self._running:
            try:
                self.metrics_store.cleanup_old_data(retention_days=7)
                logger.info("Completed data cleanup")
            except Exception as e:
                logger.error(f"Error in cleanup: {e}")
            
            await asyncio.sleep(3600 * 6)  # Every 6 hours
    
    async def _daily_report_loop(self):
        """Send daily summary reports"""
        while self._running:
            try:
                stats = self.metrics_store.get_statistics()
                stats['containers_monitored'] = len(self.config.containers)
                
                # Calculate averages
                total_cpu = 0
                total_memory = 0
                count = 0
                
                for container_config in self.config.containers:
                    metrics = self.metrics_store.get_metrics_history(container_config.name, hours=24)
                    if metrics:
                        total_cpu += sum(m.cpu_percent for m in metrics) / len(metrics)
                        total_memory += sum(m.memory_percent for m in metrics) / len(metrics)
                        count += 1
                
                stats['avg_cpu'] = total_cpu / count if count > 0 else 0
                stats['avg_memory'] = total_memory / count if count > 0 else 0
                stats['predictions'] = 0  # Would need to count from DB
                
                await self.alert_manager.send_daily_report(stats)
                
            except Exception as e:
                logger.error(f"Error sending daily report: {e}")
            
            await asyncio.sleep(86400)  # Once per day


async def main():
    """Main entry point"""
    config = load_config()
    agent = ContainerMonitorAgent(config)
    
    # Handle shutdown signals
    loop = asyncio.get_event_loop()
    
    def signal_handler():
        logger.info("Received shutdown signal")
        asyncio.create_task(agent.stop())
    
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, signal_handler)
    
    await agent.start()


if __name__ == "__main__":
    asyncio.run(main())
