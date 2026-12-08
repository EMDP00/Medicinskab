
-- Brugere
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    pin_hash VARCHAR(255) NULL,
    active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- RFID-kort
CREATE TABLE IF NOT EXISTS rfid_cards (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    card_uid VARCHAR(100) NOT NULL UNIQUE,
    active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

-- Medicinskabe
CREATE TABLE IF NOT EXISTS cabinets (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    location VARCHAR(150),
    active BOOLEAN DEFAULT TRUE
);

-- Medicin
CREATE TABLE IF NOT EXISTS medications (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    description TEXT,
    unit VARCHAR(50) NOT NULL DEFAULT 'dosis',
    active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Beholdning
CREATE TABLE IF NOT EXISTS inventory (
    id INT AUTO_INCREMENT PRIMARY KEY,
    cabinet_id INT NOT NULL,
    medication_id INT NOT NULL,
    quantity INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY unique_cabinet_medication (cabinet_id, medication_id),
    FOREIGN KEY (cabinet_id) REFERENCES cabinets(id),
    FOREIGN KEY (medication_id) REFERENCES medications(id)
);

-- Adgangslog: ét scan = én række.
-- Brugeren findes via card_uid -> rfid_cards -> users.
-- scan_id er UNIQUE, så et scan, som ESP32 sender igen, kun logges én gang.
CREATE TABLE IF NOT EXISTS access_logs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    scan_id VARCHAR(64) NOT NULL UNIQUE,
    cabinet_id INT NULL,
    card_uid VARCHAR(100) NOT NULL,
    granted BOOLEAN NOT NULL,
    source ENUM('server', 'pi') NOT NULL DEFAULT 'server',
    offline BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_access_card (card_uid),
    FOREIGN KEY (cabinet_id) REFERENCES cabinets(id)
);

-- Medicinudtagninger
CREATE TABLE IF NOT EXISTS dispensing_logs (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    cabinet_id INT NOT NULL,
    medication_id INT NOT NULL,
    quantity INT NOT NULL DEFAULT 1,
    camera_verified BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (cabinet_id) REFERENCES cabinets(id),
    FOREIGN KEY (medication_id) REFERENCES medications(id)
);

-- Kameraoptagelser og billeder
CREATE TABLE IF NOT EXISTS camera_images (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    dispensing_id BIGINT,
    image_path VARCHAR(500) NOT NULL,
    captured_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (dispensing_id) REFERENCES dispensing_logs(id)
);

-- Systemhændelser
CREATE TABLE IF NOT EXISTS events (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    event_type VARCHAR(100) NOT NULL,
    description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Testdata: ét skab og de tre testkort fra serverguiden.
INSERT INTO cabinets (id, name, location) VALUES
    (1, 'Medicinskab 1', 'Demo');

INSERT INTO users (id, name) VALUES
    (1, 'Testbruger 1'),
    (2, 'Testbruger 2'),
    (3, 'Testbruger 3');

INSERT INTO rfid_cards (user_id, card_uid) VALUES
    (1, '01:02:03:04'),
    (2, '11:22:33:44'),
    (3, 'C0:FF:EE:99');

-- De to genstande, som kameramodellen genkender (navnene skal matche OBJECTS på Pi'en).
INSERT INTO medications (name, unit) VALUES
    ('Medicinkasse', 'stk'),
    ('Medicinbeholder', 'stk');
