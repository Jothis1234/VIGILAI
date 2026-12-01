-- ==========================================================
-- AI-Based Sleep and Drowsiness Detection System
-- Database Schema for MySQL / phpMyAdmin (XAMPP)
-- Database Name: sleep_detector
-- ==========================================================

CREATE DATABASE IF NOT EXISTS `sleep_detector`
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE `sleep_detector`;

-- ----------------------------------------------------------
-- 1. Users Table (Authentication & User Profiles)
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS `users` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `username` VARCHAR(50) NOT NULL UNIQUE,
    `email` VARCHAR(100) NOT NULL UNIQUE,
    `full_name` VARCHAR(100) DEFAULT 'Student Researcher',
    `password_hash` VARCHAR(255) NOT NULL,
    `role` VARCHAR(20) DEFAULT 'user',
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------
-- 2. Monitoring Sessions Table (Session Logs & Summary Stats)
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS `monitoring_sessions` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `user_id` INT NULL,
    `session_name` VARCHAR(120) NOT NULL DEFAULT 'Live Monitoring Session',
    `start_time` DATETIME NOT NULL,
    `end_time` DATETIME NULL,
    `duration_seconds` INT DEFAULT 0,
    `drowsiness_events_count` INT DEFAULT 0,
    `eye_closure_events_count` INT DEFAULT 0,
    `yawn_events_count` INT DEFAULT 0,
    `avg_drowsiness_level` DECIMAL(5,2) DEFAULT 0.00,
    `status` VARCHAR(20) DEFAULT 'completed',
    `notes` TEXT NULL,
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT `fk_session_user` FOREIGN KEY (`user_id`) 
        REFERENCES `users` (`id`) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------
-- 3. Detection Events Table (Granular Telemetry Log)
-- ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS `detection_events` (
    `id` INT AUTO_INCREMENT PRIMARY KEY,
    `session_id` INT NOT NULL,
    `event_type` VARCHAR(50) NOT NULL, -- 'prolonged_eye_closure', 'yawn_detected', 'head_drop', 'high_drowsiness_score'
    `severity` VARCHAR(20) DEFAULT 'MEDIUM', -- 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'
    `ear_value` DECIMAL(5,3) NULL,
    `mar_value` DECIMAL(5,3) NULL,
    `head_pitch` DECIMAL(6,2) NULL,
    `head_roll` DECIMAL(6,2) NULL,
    `drowsiness_score` DECIMAL(5,2) NULL,
    `timestamp` DATETIME NOT NULL,
    `details` VARCHAR(255) NULL,
    CONSTRAINT `fk_event_session` FOREIGN KEY (`session_id`) 
        REFERENCES `monitoring_sessions` (`id`) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------
-- Indexes for High Performance Queries and Analytics
-- ----------------------------------------------------------
CREATE INDEX idx_sessions_start_time ON `monitoring_sessions`(`start_time`);
CREATE INDEX idx_events_session ON `detection_events`(`session_id`);
CREATE INDEX idx_events_type ON `detection_events`(`event_type`);
CREATE INDEX idx_events_timestamp ON `detection_events`(`timestamp`);

-- ----------------------------------------------------------
-- Seed Initial User & Baseline Research Demo Session
-- ----------------------------------------------------------
INSERT IGNORE INTO `users` (`id`, `username`, `email`, `full_name`, `password_hash`, `role`)
VALUES (1, 'student', 'student@sleepai.local', 'BCA Final Year Student', 'pbkdf2:sha256:600000$dummyhash$sleepai', 'admin');

INSERT IGNORE INTO `monitoring_sessions` (
    `id`, `user_id`, `session_name`, `start_time`, `end_time`, `duration_seconds`, 
    `drowsiness_events_count`, `eye_closure_events_count`, `yawn_events_count`, 
    `avg_drowsiness_level`, `status`, `notes`
) VALUES (
    1, 1, 'Initial Benchmark Session', 
    DATE_SUB(NOW(), INTERVAL 2 HOUR), DATE_SUB(NOW(), INTERVAL 1 HOUR), 
    3600, 3, 4, 2, 28.50, 'completed', 'Baseline calibration session'
);

INSERT IGNORE INTO `detection_events` (
    `id`, `session_id`, `event_type`, `severity`, `ear_value`, `mar_value`, 
    `head_pitch`, `head_roll`, `drowsiness_score`, `timestamp`, `details`
) VALUES 
(1, 1, 'prolonged_eye_closure', 'HIGH', 0.182, 0.245, -8.40, 2.10, 78.40, DATE_SUB(NOW(), INTERVAL 105 MINUTE), 'Eyes closed for 1.4 seconds'),
(2, 1, 'yawn_detected', 'MEDIUM', 0.254, 0.720, -5.20, -1.30, 52.00, DATE_SUB(NOW(), INTERVAL 85 MINUTE), 'Mouth aspect ratio exceeded threshold (0.72)'),
(3, 1, 'head_drop', 'CRITICAL', 0.165, 0.310, -22.50, 4.20, 89.20, DATE_SUB(NOW(), INTERVAL 70 MINUTE), 'Head nod detected with eyes closed');
