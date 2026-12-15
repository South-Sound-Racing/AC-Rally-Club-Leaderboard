BEGIN TRANSACTION;
CREATE TABLE entries (
    id               INTEGER PRIMARY KEY,
    stage_id         INTEGER NOT NULL REFERENCES stages(id) ON DELETE CASCADE,
    user_id          TEXT NOT NULL,
    time_ms          INTEGER NOT NULL,
    car              TEXT NOT NULL,
    car_class        TEXT,
    conditions       TEXT NOT NULL,
    proof_channel_id INTEGER,
    proof_message_id INTEGER,
    proof_url        TEXT,
    created_at       INTEGER NOT NULL
);
INSERT INTO "entries" VALUES(1,13,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw',425495,'Alpine - A110 1.8 - 1973','H2','Dry',1582255893888766118,1582268143370240092,'https://discord.com/channels/1425926912693239900/1582255893888766118/1582268143370240092',1797312522);
CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
INSERT INTO "meta" VALUES('updates_seen_date','1795100420');
INSERT INTO "meta" VALUES('updates_checked_at','1797309635.5841098');
INSERT INTO "meta" VALUES('cursor','1582260865548419213');
CREATE TABLE stages (
    id        INTEGER PRIMARY KEY,
    rally     TEXT NOT NULL,
    stage     TEXT NOT NULL,
    surface   TEXT,
    aliases   TEXT,
    thread_id INTEGER NOT NULL
);
INSERT INTO "stages" VALUES(1,'Alsace','Vallée de Munster Descente','Tarmac',NULL,1582255848132968489);
INSERT INTO "stages" VALUES(2,'Alsace','Vallée de Munster Montée','Tarmac',NULL,1582255849429147790);
INSERT INTO "stages" VALUES(3,'Alsace','Forêt de Munster','Tarmac',NULL,1582255850964389909);
INSERT INTO "stages" VALUES(4,'Alsace','Luttenbach près Munster','Tarmac',NULL,1582255852318884003);
INSERT INTO "stages" VALUES(5,'Alsace','Col du petit Ballon','Tarmac',NULL,1582255853719781457);
INSERT INTO "stages" VALUES(6,'Alsace','Sommet de Munster','Tarmac',NULL,1582255855015952396);
INSERT INTO "stages" VALUES(7,'Alsace','Steigenbach','Tarmac',NULL,1582255855909212283);
INSERT INTO "stages" VALUES(8,'Alsace','Forêt de Saverne','Tarmac',NULL,1582255858283315344);
INSERT INTO "stages" VALUES(9,'Alsace','Obersteigen','Tarmac',NULL,1582255859495604245);
INSERT INTO "stages" VALUES(10,'Alsace','La traversée de La Mossig','Tarmac',NULL,1582255860594376726);
INSERT INTO "stages" VALUES(11,'Greece','Elatia - Zeli','Gravel',NULL,1582255891179380838);
INSERT INTO "stages" VALUES(12,'Greece','Zeli - Elatia','Gravel',NULL,1582255893066686476);
INSERT INTO "stages" VALUES(13,'Greece','Elatia','Gravel',NULL,1582255893888766118);
INSERT INTO "stages" VALUES(14,'Greece','Elatia Reverse','Gravel',NULL,1582255895239204906);
INSERT INTO "stages" VALUES(15,'Greece','Zeli','Gravel',NULL,1582255896719786140);
INSERT INTO "stages" VALUES(16,'Greece','Zeli Reverse','Gravel',NULL,1582255899538620488);
INSERT INTO "stages" VALUES(17,'Greece','Loutraki - Aghii Theodori','Gravel',NULL,1582255900398194800);
INSERT INTO "stages" VALUES(18,'Greece','Aghii Theodori - Loutraki','Gravel',NULL,1582255901514014743);
INSERT INTO "stages" VALUES(19,'Greece','New Loutraki','Gravel',NULL,1582255902801661975);
INSERT INTO "stages" VALUES(20,'Greece','New Loutraki Reverse','Gravel',NULL,1582255904357617705);
INSERT INTO "stages" VALUES(21,'Greece','Aghii Theodori','Gravel',NULL,1582255934351212616);
INSERT INTO "stages" VALUES(22,'Greece','Aghii Theodori Reverse','Gravel',NULL,1582255936402096219);
INSERT INTO "stages" VALUES(23,'Monte Carlo','La Bollène-Vésubie - Peïra Cava','Tarmac',NULL,1582255936914063414);
INSERT INTO "stages" VALUES(24,'Monte Carlo','Peïra Cava - La Bollène-Vésubie','Tarmac',NULL,1582255939057356851);
INSERT INTO "stages" VALUES(25,'Monte Carlo','La Bollène-Vésubie - Turini','Tarmac',NULL,1582255941322014761);
INSERT INTO "stages" VALUES(26,'Monte Carlo','Turini - La Bollène-Vésubie','Tarmac',NULL,1582255943259914291);
INSERT INTO "stages" VALUES(27,'Monte Carlo','Turini - Peïra Cava','Tarmac',NULL,1582255944409288726);
INSERT INTO "stages" VALUES(28,'Monte Carlo','Peïra Cava - Turini','Tarmac',NULL,1582255945323384894);
INSERT INTO "stages" VALUES(29,'Monte Carlo','Pra d''Alart','Tarmac',NULL,1582255946825203713);
INSERT INTO "stages" VALUES(30,'Monte Carlo','Sommet de Turini','Tarmac',NULL,1582255947726983281);
INSERT INTO "stages" VALUES(31,'Monte Carlo','Sisteron - St. Geniez','Tarmac',NULL,1582255977204555879);
INSERT INTO "stages" VALUES(32,'Monte Carlo','St. Geniez - Sisteron','Tarmac',NULL,1582255978215116821);
INSERT INTO "stages" VALUES(33,'Monte Carlo','Sisteron - Mézien','Tarmac',NULL,1582255979314028618);
INSERT INTO "stages" VALUES(34,'Monte Carlo','Mézien - Sisteron','Tarmac',NULL,1582255980425773097);
INSERT INTO "stages" VALUES(35,'Monte Carlo','Mézien - St. Geniez','Tarmac',NULL,1582255981331746900);
INSERT INTO "stages" VALUES(36,'Monte Carlo','St. Geniez - Mézien','Tarmac',NULL,1582255982741037278);
INSERT INTO "stages" VALUES(37,'Wales','Cwmbiga - Afon Biga','Gravel',NULL,1582255984095526943);
INSERT INTO "stages" VALUES(38,'Wales','Afon Biga - Cwmbiga','Gravel',NULL,1582255985874047098);
INSERT INTO "stages" VALUES(39,'Wales','Cwmbiga - Fedw Fain','Gravel',NULL,1582255987601965080);
INSERT INTO "stages" VALUES(40,'Wales','Fedw Fain - Cwmbiga','Gravel',NULL,1582255989304852521);
INSERT INTO "stages" VALUES(41,'Wales','Banc Gwyn - Afon Biga','Gravel',NULL,1582256020216877080);
INSERT INTO "stages" VALUES(42,'Wales','Afon Biga - Banc Gwyn','Gravel',NULL,1582256023962656829);
INSERT INTO "stages" VALUES(43,'Wales','Afon Bidno - Severn','Gravel',NULL,1582256025917067325);
INSERT INTO "stages" VALUES(44,'Wales','Severn - Afon Bidno','Gravel',NULL,1582256026642550956);
INSERT INTO "stages" VALUES(45,'Livigno','Main Circuit','Ice',NULL,1582256030312566897);
INSERT INTO "stages" VALUES(46,'Livigno','Main Circuit Reverse','Ice',NULL,1582256032300666973);
CREATE TABLE submissions (
    id         INTEGER PRIMARY KEY,
    message_id INTEGER NOT NULL UNIQUE,
    author_id  TEXT NOT NULL,
    status     TEXT NOT NULL,
    card_id    INTEGER,
    card_hash  TEXT,
    note       TEXT,
    stage_id   INTEGER,
    rally      TEXT,
    stage      TEXT,
    time_ms    INTEGER,
    car        TEXT,
    car_class  TEXT,
    conditions TEXT,
    ocr_notes  TEXT,
    entry_id   INTEGER,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
INSERT INTO "submissions" VALUES(1,1582256852811386981,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','logged',1582260865548419213,'8b0fc389bd5f3fac',NULL,13,'Greece','Elatia',425495,'Alpine - A110 1.8 - 1973','H2','Dry',NULL,1,1797310786,1797312522);
CREATE INDEX idx_entries_stage ON entries (stage_id, user_id, time_ms);
COMMIT;
