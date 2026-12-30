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
INSERT INTO "entries" VALUES(2,11,'EPO5Eu0sLYMO2hQIx4tGPTHLg_M_O6md',483297,'Subaru - Impreza S3 - 1993',NULL,'Dry · Day',1582255891179380838,1582600651475525683,'https://discord.com/channels/1425926912693239900/1582255891179380838/1582600651475525683',1797391798);
INSERT INTO "entries" VALUES(3,11,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw',425495,'Alpine - A110 1.8 - 1973','H2','Dry · Day',1582255891179380838,1582609281080102982,'https://discord.com/channels/1425926912693239900/1582255891179380838/1582609281080102982',1797393855);
INSERT INTO "entries" VALUES(4,47,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw',857068,'Alpine - A110 1.8 - 1973','H2','Snow · Day',1583003787650400378,1583003790091624551,'https://discord.com/channels/1425926912693239900/1583003787650400378/1583003790091624551',1797487913);
INSERT INTO "entries" VALUES(5,23,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw',871978,'Alpine - A110 1.8 - 1973','H2','Dry · Day',1582255936914063414,1583010316877299763,'https://discord.com/channels/1425926912693239900/1582255936914063414/1583010316877299763',1797489470);
INSERT INTO "entries" VALUES(6,1,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw',406074,'Alpine - A110 1.8 - 1973','H2','Snow · Day',1582255848132968489,1583020603982483496,'https://discord.com/channels/1425926912693239900/1582255848132968489/1583020603982483496',1797491922);
INSERT INTO "entries" VALUES(7,6,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw',200217,'Alpine - A110 1.8 - 1973','H2','Wet · Day',1582255855015952396,1583330998639272108,'https://discord.com/channels/1425926912693239900/1582255855015952396/1583330998639272108',1797565926);
INSERT INTO "entries" VALUES(8,1,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw',394922,'Alpine - A110 1.8 - 1973','H2','Snow · Day',1582255848132968489,1583340048655323198,'https://discord.com/channels/1425926912693239900/1582255848132968489/1583340048655323198',1797568084);
INSERT INTO "entries" VALUES(9,6,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw',195044,'Alpine - A110 1.8 - 1973','H2','Snow · Day',1582255855015952396,1583340310157594624,'https://discord.com/channels/1425926912693239900/1582255855015952396/1583340310157594624',1797568146);
INSERT INTO "entries" VALUES(10,6,'Z1ZDSLBrSayBF8O5PF34nv3ajxgaJvnt',176135,'Audi - Quattro Gr.4 - 1981',NULL,'Dry · Day',1582255855015952396,1585668041541165059,'https://discord.com/channels/1425926912693239900/1582255855015952396/1585668041541165059',1798123120);
INSERT INTO "entries" VALUES(11,1,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw',388385,'Lancia - Stratos HF - 1976','H1','Snow · Day',1586258185466159277,1586258188326539395,'https://discord.com/channels/1425926912693239900/1586258185466159277/1586258188326539395',1798263822);
INSERT INTO "entries" VALUES(12,6,'Z1ZDSLBrSayBF8O5PF34nv3ajxgaJvnt',169039,'Audi - Quattro Gr.4 - 1981','H1','Snow · Day',1586267231195627648,1586267234840346674,'https://discord.com/channels/1425926912693239900/1586267231195627648/1586267234840346674',1798265979);
INSERT INTO "entries" VALUES(13,1,'Z1ZDSLBrSayBF8O5PF34nv3ajxgaJvnt',371784,'Audi - Quattro Gr.4 - 1981','H1','Snow · Day',1582255848132968489,1586418122943107223,'https://discord.com/channels/1425926912693239900/1582255848132968489/1586418122943107223',1798301954);
CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
INSERT INTO "meta" VALUES('updates_seen_date','1795100420');
INSERT INTO "meta" VALUES('updates_checked_at','1798599016.1869004');
INSERT INTO "meta" VALUES('cursor','1586325529035018403');
INSERT INTO "meta" VALUES('standings_message_id','1582275773048291431');
INSERT INTO "meta" VALUES('standings_hash','3e25be3fa80952ad');
INSERT INTO "meta" VALUES('latest_change','{"user": "Z1ZDSLBrSayBF8O5PF34nv3ajxgaJvnt", "place": 1, "stage_id": 1, "gained": 3, "entry_id": 13}');
CREATE TABLE stages (
    id        INTEGER PRIMARY KEY,
    rally     TEXT NOT NULL,
    stage     TEXT NOT NULL,
    surface   TEXT,
    aliases   TEXT,
    thread_id INTEGER NOT NULL
, weather TEXT);
INSERT INTO "stages" VALUES(1,'Alsace','Vallée de Munster Descente','Tarmac','bag',1582255848132968489,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(2,'Alsace','Vallée de Munster Montée','Tarmac',NULL,1582255849429147790,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(3,'Alsace','Forêt de Munster','Tarmac',NULL,1582255850964389909,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(4,'Alsace','Luttenbach près Munster','Tarmac',NULL,1582255852318884003,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(5,'Alsace','Col du petit Ballon','Tarmac',NULL,1582255853719781457,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(6,'Alsace','Sommet de Munster','Tarmac','som on de Munster',1582255855015952396,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(7,'Alsace','Steigenbach','Tarmac',NULL,1582255855909212283,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(8,'Alsace','Forêt de Saverne','Tarmac',NULL,1582255858283315344,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(9,'Alsace','Obersteigen','Tarmac',NULL,1582255859495604245,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(10,'Alsace','La traversée de La Mossig','Tarmac',NULL,1582255860594376726,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(11,'Greece','Elatia - Zeli','Gravel',NULL,1582255891179380838,'Dry|Wet');
INSERT INTO "stages" VALUES(12,'Greece','Zeli - Elatia','Gravel',NULL,1582255893066686476,'Dry|Wet');
INSERT INTO "stages" VALUES(13,'Greece','Elatia','Gravel',NULL,1582255893888766118,'Dry|Wet');
INSERT INTO "stages" VALUES(14,'Greece','Elatia Reverse','Gravel',NULL,1582255895239204906,'Dry|Wet');
INSERT INTO "stages" VALUES(15,'Greece','Zeli','Gravel',NULL,1582255896719786140,'Dry|Wet');
INSERT INTO "stages" VALUES(16,'Greece','Zeli Reverse','Gravel',NULL,1582255899538620488,'Dry|Wet');
INSERT INTO "stages" VALUES(17,'Greece','Loutraki - Aghii Theodori','Gravel',NULL,1582255900398194800,'Dry|Wet');
INSERT INTO "stages" VALUES(18,'Greece','Aghii Theodori - Loutraki','Gravel',NULL,1582255901514014743,'Dry|Wet');
INSERT INTO "stages" VALUES(19,'Greece','New Loutraki','Gravel',NULL,1582255902801661975,'Dry|Wet');
INSERT INTO "stages" VALUES(20,'Greece','New Loutraki Reverse','Gravel',NULL,1582255904357617705,'Dry|Wet');
INSERT INTO "stages" VALUES(21,'Greece','Aghii Theodori','Gravel',NULL,1582255934351212616,'Dry|Wet');
INSERT INTO "stages" VALUES(22,'Greece','Aghii Theodori Reverse','Gravel',NULL,1582255936402096219,'Dry|Wet');
INSERT INTO "stages" VALUES(23,'Monte Carlo','La Bollène-Vésubie - Peïra Cava','Tarmac',NULL,1582255936914063414,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(24,'Monte Carlo','Peïra Cava - La Bollène-Vésubie','Tarmac',NULL,1582255939057356851,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(25,'Monte Carlo','La Bollène-Vésubie - Turini','Tarmac',NULL,1582255941322014761,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(26,'Monte Carlo','Turini - La Bollène-Vésubie','Tarmac',NULL,1582255943259914291,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(27,'Monte Carlo','Turini - Peïra Cava','Tarmac',NULL,1582255944409288726,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(28,'Monte Carlo','Peïra Cava - Turini','Tarmac',NULL,1582255945323384894,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(29,'Monte Carlo','Pra d''Alart','Tarmac',NULL,1582255946825203713,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(30,'Monte Carlo','Sommet de Turini','Tarmac',NULL,1582255947726983281,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(31,'Monte Carlo','Sisteron - St. Geniez','Tarmac',NULL,1582255977204555879,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(32,'Monte Carlo','St. Geniez - Sisteron','Tarmac',NULL,1582255978215116821,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(33,'Monte Carlo','Sisteron - Mézien','Tarmac',NULL,1582255979314028618,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(34,'Monte Carlo','Mézien - Sisteron','Tarmac',NULL,1582255980425773097,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(35,'Monte Carlo','Mézien - St. Geniez','Tarmac',NULL,1582255981331746900,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(36,'Monte Carlo','St. Geniez - Mézien','Tarmac',NULL,1582255982741037278,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(37,'Wales','Cwmbiga - Afon Biga','Gravel',NULL,1582255984095526943,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(38,'Wales','Afon Biga - Cwmbiga','Gravel',NULL,1582255985874047098,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(39,'Wales','Cwmbiga - Fedw Fain','Gravel',NULL,1582255987601965080,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(40,'Wales','Fedw Fain - Cwmbiga','Gravel',NULL,1582255989304852521,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(41,'Wales','Banc Gwyn - Afon Biga','Gravel',NULL,1582256020216877080,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(42,'Wales','Afon Biga - Banc Gwyn','Gravel',NULL,1582256023962656829,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(43,'Wales','Afon Bidno - Severn','Gravel',NULL,1582256025917067325,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(44,'Wales','Severn - Afon Bidno','Gravel',NULL,1582256026642550956,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(45,'Livigno','Main Circuit','Ice',NULL,1582256030312566897,NULL);
INSERT INTO "stages" VALUES(46,'Livigno','Main Circuit Reverse','Ice',NULL,1582256032300666973,NULL);
INSERT INTO "stages" VALUES(47,'Sweden','Vargåsvägen','Snow','Vargdsvdgen',1583003787650400378,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(48,'Sweden','Vargåsvägen East','Snow',NULL,1586541254139846828,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(49,'Sweden','Vargåsvägen West','Snow',NULL,1586541255112790138,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(50,'Sweden','Vargåsvägen South','Snow',NULL,1586541256669003892,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(51,'Sweden','Ransbysätter','Snow',NULL,1586541257784565945,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(52,'Sweden','Ransbysätter - 12 km','Snow',NULL,1586541258594320528,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(53,'Sweden','Ransbysätter West','Snow',NULL,1586541260041363487,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(54,'Sweden','Ransbysätter South','Snow',NULL,1586541261354041479,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(55,'Sweden','Yxtjärnshöjden - 12 km','Snow',NULL,1586541262964658348,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(56,'Sweden','Yxtjärnshöjden - 7 km','Snow',NULL,1586541264113893511,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(57,'Sweden','Yxtjärnshöjden East','Snow',NULL,1586541264940179517,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(58,'Sweden','Gravendal','Snow',NULL,1586541297127391305,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(59,'Sweden','Gravendal West','Snow',NULL,1586541297983037601,'Dry|Wet|Snow');
INSERT INTO "stages" VALUES(60,'Sweden','Gravendal East','Snow',NULL,1586541298951659602,'Dry|Wet|Snow');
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
, weather TEXT, daytime TEXT);
INSERT INTO "submissions" VALUES(1,1582256852811386981,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','logged',1582260865548419213,'8b0fc389bd5f3fac',NULL,13,'Greece','Elatia',425495,'Alpine - A110 1.8 - 1973','H2','Dry',NULL,1,1797310786,1797312522,NULL,NULL);
INSERT INTO "submissions" VALUES(2,1582582309960548555,'EPO5Eu0sLYMO2hQIx4tGPTHLg_M_O6md','rejected',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,1797389670,1797389671,NULL,NULL);
INSERT INTO "submissions" VALUES(3,1582597489167573004,'EPO5Eu0sLYMO2hQIx4tGPTHLg_M_O6md','rejected',NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,1797391094,1797391095,NULL,NULL);
INSERT INTO "submissions" VALUES(4,1582599251257724970,'EPO5Eu0sLYMO2hQIx4tGPTHLg_M_O6md','logged',1582599470015713281,'6906ecfe074be8b3',NULL,11,'Greece','Elatia - Zeli',483297,'Subaru - Impreza S3 - 1993',NULL,NULL,NULL,2,1797391515,1797391799,'Dry','Day');
INSERT INTO "submissions" VALUES(5,1582604393193144400,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','cancelled',1582604784517779568,'ff8222dbd4751d47',NULL,13,'Greece','Elatia',NULL,NULL,NULL,NULL,'Couldn''t find your highlighted row.
Elatia - Zeli is a different stage. If that''s the one you drove, reply `stage Greece · Elatia - Zeli`.
Elatia Reverse is a different stage. If that''s the one you drove, reply `stage Greece · Elatia Reverse`.',NULL,1797392782,1797393726,'Dry','Day');
INSERT INTO "submissions" VALUES(6,1582608787582361682,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','logged',1582609031456100373,'2acd2deb39414d20',NULL,11,'Greece','Elatia - Zeli',425495,'Alpine - A110 1.8 - 1973','H2',NULL,NULL,3,1797393794,1797393856,'Dry','Day');
INSERT INTO "submissions" VALUES(7,1583003218185691178,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','logged',1583003437354713190,'7e41d21a01afc8f2',NULL,47,'Sweden','Vargdsvdgen',857068,'Alpine - A110 1.8 - 1973','H2',NULL,NULL,4,1797487828,1797487914,'Snow','Day');
INSERT INTO "submissions" VALUES(8,1583008384507052216,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','logged',1583008713269182525,'4c77216d52edeccb',NULL,23,'Monte Carlo','La Bollène-Vésubie - Peïra Cava',871978,'Alpine - A110 1.8 - 1973','H2',NULL,NULL,5,1797489086,1797489471,'Dry','Day');
INSERT INTO "submissions" VALUES(9,1583020080978206833,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','logged',1583020224444366929,'6eecd9aea6b09f56',NULL,1,'Alsace','Vallée de Munster Descente',406074,'Alpine - A110 1.8 - 1973','H2',NULL,NULL,6,1797491830,1797491923,'Snow','Day');
INSERT INTO "submissions" VALUES(10,1583310162611933394,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','logged',1583312718453280799,'f52216c2cb86af39',NULL,6,'Alsace','Sommet de Munster',200217,'Alpine - A110 1.8 - 1973','H2',NULL,NULL,7,1797561567,1797565927,'Wet','Day');
INSERT INTO "submissions" VALUES(11,1583315661344739418,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','logged',1583330969233006724,'771a58a21af79919',NULL,1,'Alsace','Vallée de Munster Descente',394922,'Alpine - A110 1.8 - 1973','H2',NULL,NULL,8,1797565918,1797568084,'Snow','Day');
INSERT INTO "submissions" VALUES(12,1583339885652086884,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','logged',1583340018645074119,'95ab723cbaf5b771',NULL,6,'Alsace','Sommet de Munster',195044,'Alpine - A110 1.8 - 1973','H2',NULL,NULL,9,1797568075,1797568147,'Snow','Day');
INSERT INTO "submissions" VALUES(13,1585482850096914567,'Z1ZDSLBrSayBF8O5PF34nv3ajxgaJvnt','logged',1585552351740166185,'f7050b63832259f7',NULL,6,'Alsace','Sommet de Munster',176135,'Audi - Quattro Gr.4 - 1981',NULL,NULL,NULL,10,1798095537,1798123122,'Dry','Day');
INSERT INTO "submissions" VALUES(14,1586235320712564997,'Z1ZDSLBrSayBF8O5PF34nv3ajxgaJvnt','logged',1586257049350569995,'dc659297cd0607e9',NULL,6,'Alsace','som on de Munster',169039,'Audi - Quattro Gr.4 - 1981','H1',NULL,NULL,12,1798263550,1798265980,'Snow','Day');
INSERT INTO "submissions" VALUES(15,1586248048642625667,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','cancelled',1586257077695946816,'6ba13309facdbeef','Still missing: stage. Reply to this card with the fix.',NULL,NULL,NULL,189311,'Lancia - Stratos HF - 1976','H1',NULL,NULL,NULL,1798263556,1798332314,'Snow','Day');
INSERT INTO "submissions" VALUES(16,1586252419896184882,'0DcGaKrfeaNW6HyTBcB8KCmjj70Zklpw','logged',1586257105088815176,'7b0c2435656f00b4',NULL,1,'Ban','bag',388385,'Lancia - Stratos HF - 1976','H1',NULL,NULL,11,1798263562,1798263823,'Snow','Day');
INSERT INTO "submissions" VALUES(17,1586286474121183333,'Z1ZDSLBrSayBF8O5PF34nv3ajxgaJvnt','logged',1586325529035018403,'7509709b3f94bed3',NULL,1,'Alsace','Vallée de Munster Descente',371784,'Audi - Quattro Gr.4 - 1981','H1',NULL,NULL,13,1798279876,1798301955,'Snow','Day');
CREATE INDEX idx_entries_stage ON entries (stage_id, user_id, time_ms);
COMMIT;
