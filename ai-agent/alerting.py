"""
Alert Management - Slack and Email notifications
"""
import asyncio
import aiohttp
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from typing import Optional, List
import logging
from config import AlertConfig

logger = logging.getLogger(__name__)


class AlertManager:
    """Manages alert notifications via Slack and Email"""
    
    def __init__(self, config: AlertConfig):
        self.config = config
        self._alert_history: List[dict] = []
        self._rate_limit_window = 300  # 5 minutes
        self._max_alerts_per_window = 10
    
    def _should_rate_limit(self, alert_key: str) -> bool:
        """Check if we should rate limit this alert"""
        now = datetime.utcnow()
        cutoff = now.timestamp() - self._rate_limit_window
        
        # Clean old alerts
        self._alert_history = [
            a for a in self._alert_history 
            if a['timestamp'] > cutoff
        ]
        
        # Count recent alerts with same key
        recent_count = sum(1 for a in self._alert_history if a['key'] == alert_key)
        
        if recent_count >= self._max_alerts_per_window:
            logger.warning(f"Rate limiting alert: {alert_key}")
            return True
        
        self._alert_history.append({
            'key': alert_key,
            'timestamp': now.timestamp()
        })
        return False
    
    async def send_alert(
        self,
        title: str,
        message: str,
        severity: str,
        container_name: Optional[str] = None,
        details: Optional[dict] = None
    ):
        """Send alert via all configured channels"""
        if not self.config.enabled:
            logger.info(f"Alerts disabled, skipping: {title}")
            return
        
        alert_key = f"{container_name}:{title}" if container_name else title
        
        if self._should_rate_limit(alert_key):
            return
        
        # Send to all channels concurrently
        tasks = []
        
        if self.config.slack_webhook_url:
            tasks.append(self._send_slack_alert(title, message, severity, container_name, details))
        
        if self.config.email_username and self.config.email_recipients:
            tasks.append(self._send_email_alert(title, message, severity, container_name, details))
        
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
    
    async def _send_slack_alert(
        self,
        title: str,
        message: str,
        severity: str,
        container_name: Optional[str],
        details: Optional[dict]
    ):
        """Send alert to Slack"""
        try:
            color = {
                'critical': '#FF0000',
                'warning': '#FFA500',
                'info': '#0000FF',
                'success': '#00FF00'
            }.get(severity.lower(), '#808080')
            
            fields = []
            if container_name:
                fields.append({
                    "title": "Container",
                    "value": container_name,
                    "short": True
                })
            
            fields.append({
                "title": "Severity",
                "value": severity.upper(),
                "short": True
            })
            
            fields.append({
                "title": "Time",
                "value": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
                "short": True
            })
            
            if details:
                for key, value in details.items():
                    fields.append({
                        "title": key.replace("_", " ").title(),
                        "value": str(value),
                        "short": True
                    })
            
            payload = {
                "channel": self.config.slack_channel,
                "attachments": [{
                    "color": color,
                    "title": f"{'[ALERT]' if severity in ['critical', 'warning'] else '[INFO]'} {title}",
                    "text": message,
                    "fields": fields,
                    "footer": "AI Container Monitor",
                    "ts": int(datetime.utcnow().timestamp())
                }]
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.config.slack_webhook_url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    if response.status != 200:
                        logger.error(f"Slack alert failed: {response.status}")
                    else:
                        logger.info(f"Slack alert sent: {title}")
        
        except Exception as e:
            logger.error(f"Failed to send Slack alert: {e}")
    
    async def _send_email_alert(
        self,
        title: str,
        message: str,
        severity: str,
        container_name: Optional[str],
        details: Optional[dict]
    ):
        """Send alert via email"""
        try:
            # Build email
            msg = MIMEMultipart('alternative')
            msg['Subject'] = f"[{severity.upper()}] {title}"
            msg['From'] = self.config.email_from
            msg['To'] = ', '.join(self.config.email_recipients)
            
            # Plain text version
            text_content = f"""
Container Monitoring Alert
==========================

Title: {title}
Severity: {severity.upper()}
Container: {container_name or 'N/A'}
Time: {datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")}

Message:
{message}
"""
            
            if details:
                text_content += "\nDetails:\n"
                for key, value in details.items():
                    text_content += f"  - {key}: {value}\n"
            
            # HTML version
            details_html = ""
            if details:
                details_html = "<h3>Details:</h3><ul>"
                for key, value in details.items():
                    details_html += f"<li><strong>{key}:</strong> {value}</li>"
                details_html += "</ul>"
            
            severity_color = {
                'critical': '#dc2626',
                'warning': '#f59e0b',
                'info': '#3b82f6',
                'success': '#10b981'
            }.get(severity.lower(), '#6b7280')
            
            html_content = f"""
            <html>
            <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                <div style="background: {severity_color}; color: white; padding: 20px; border-radius: 8px 8px 0 0;">
                    <h1 style="margin: 0;">{title}</h1>
                    <p style="margin: 5px 0 0 0; opacity: 0.9;">Severity: {severity.upper()}</p>
                </div>
                <div style="background: #f9fafb; padding: 20px; border-radius: 0 0 8px 8px;">
                    <p><strong>Container:</strong> {container_name or 'N/A'}</p>
                    <p><strong>Time:</strong> {datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")}</p>
                    <div style="background: white; padding: 15px; border-radius: 4px; margin: 15px 0;">
                        <p>{message}</p>
                    </div>
                    {details_html}
                    <hr style="border: none; border-top: 1px solid #e5e7eb; margin: 20px 0;">
                    <p style="color: #6b7280; font-size: 12px;">
                        Sent by AI Container Monitoring Agent
                    </p>
                </div>
            </body>
            </html>
            """
            
            msg.attach(MIMEText(text_content, 'plain'))
            msg.attach(MIMEText(html_content, 'html'))
            
            # Send email (run in executor to not block)
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, self._send_smtp_email, msg)
            
            logger.info(f"Email alert sent: {title}")
        
        except Exception as e:
            logger.error(f"Failed to send email alert: {e}")
    
    def _send_smtp_email(self, msg: MIMEMultipart):
        """Send email via SMTP"""
        with smtplib.SMTP(self.config.email_smtp_host, self.config.email_smtp_port) as server:
            server.starttls()
            server.login(self.config.email_username, self.config.email_password)
            server.send_message(msg)
    
    async def send_recovery_notification(
        self,
        container_name: str,
        issue_type: str,
        downtime_seconds: int
    ):
        """Send recovery notification"""
        await self.send_alert(
            title=f"Container Recovered: {container_name}",
            message=f"The container has recovered from {issue_type}. Total downtime: {downtime_seconds} seconds.",
            severity="success",
            container_name=container_name,
            details={
                "issue_type": issue_type,
                "downtime_seconds": downtime_seconds
            }
        )
    
    async def send_daily_report(self, stats: dict):
        """Send daily summary report"""
        message = f"""
Daily Container Health Summary:
- Total containers monitored: {stats.get('containers_monitored', 0)}
- Total restarts (24h): {stats.get('restarts_24h', 0)}
- Active alerts: {stats.get('active_alerts', 0)}
- Average CPU usage: {stats.get('avg_cpu', 0):.1f}%
- Average Memory usage: {stats.get('avg_memory', 0):.1f}%
- Predictions generated: {stats.get('predictions', 0)}
"""
        
        await self.send_alert(
            title="Daily Container Health Report",
            message=message,
            severity="info",
            details=stats
        )
