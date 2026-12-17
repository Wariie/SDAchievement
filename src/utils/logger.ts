// utils/logger.ts

/**
 * Centralized logging service for the SDAchievement plugin
 * Provides consistent logging with configurable levels and production-friendly output
 */

export enum LogLevel {
  DEBUG = 0,
  INFO = 1,
  WARN = 2,
  ERROR = 3,
  NONE = 4
}

export interface LogConfig {
  level: LogLevel;
  prefix: string;
  enableTimestamp: boolean;
  enableStackTrace: boolean;
}

class Logger {
  private config: LogConfig;
  
  constructor() {
    // Default configuration - can be overridden
    this.config = {
      level: process.env.NODE_ENV === 'production' ? LogLevel.WARN : LogLevel.DEBUG,
      prefix: '[SDAchievement]',
      enableTimestamp: true,
      enableStackTrace: false
    };
  }

  private shouldLog(level: LogLevel): boolean {
    return level >= this.config.level;
  }

  private formatMessage(level: string, message: string): string {
    const timestamp = this.config.enableTimestamp 
      ? `[${new Date().toISOString()}]` 
      : '';
    
    return `${timestamp} ${this.config.prefix} [${level}] ${message}`;
  }

  private logWithLevel(level: LogLevel, levelName: string, message: string, ...args: any[]): void {
    if (!this.shouldLog(level)) return;

    const formattedMessage = this.formatMessage(levelName, message);
    
    switch (level) {
      case LogLevel.DEBUG:
        console.debug(formattedMessage, ...args);
        break;
      case LogLevel.INFO:
        console.info(formattedMessage, ...args);
        break;
      case LogLevel.WARN:
        console.warn(formattedMessage, ...args);
        break;
      case LogLevel.ERROR:
        console.error(formattedMessage, ...args);
        if (this.config.enableStackTrace) {
          console.trace();
        }
        break;
    }
  }

  debug(message: string, ...args: any[]): void {
    this.logWithLevel(LogLevel.DEBUG, 'DEBUG', message, ...args);
  }

  info(message: string, ...args: any[]): void {
    this.logWithLevel(LogLevel.INFO, 'INFO', message, ...args);
  }

  warn(message: string, ...args: any[]): void {
    this.logWithLevel(LogLevel.WARN, 'WARN', message, ...args);
  }

  error(message: string, ...args: any[]): void {
    this.logWithLevel(LogLevel.ERROR, 'ERROR', message, ...args);
  }
}

// Export singleton instance
export const logger = new Logger();
