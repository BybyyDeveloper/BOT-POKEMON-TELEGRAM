# 🎮 Rekap Informasi Pokemon RPG Bot

> Bot Telegram game RPG bertema Pokemon — menangkap, battle, guild, dan lebih banyak lagi.

---

## 🤖 Informasi Teknis

| Item | Detail |
|---|---|
| Bahasa | Python 3.11 |
| Framework | python-telegram-bot 21.3 |
| Database | SQLite (`pokemon_rpg.db`) via SQLAlchemy 2.0 |
| Scheduler | APScheduler |
| Token | Dari environment secret `TELEGRAM_BOT_TOKEN` |
| Owner ID | `5668390220` |

---

## 📋 Perintah Player

### 🌟 Perintah Utama
| Perintah | Fungsi |
|---|---|
| `/start` | Daftar & mulai bermain |
| `/menu` | Menu utama interaktif (tombol inline) |
| `/profile` | Lihat profil trainer (level, koin, gems, stats) |
| `/inventory` | Lihat item yang dimiliki |
| `/leaderboard` | Papan peringkat global (Catches, Koin, Level) |

### 🎒 Manajemen Pokemon
| Perintah | Fungsi |
|---|---|
| `/mypokemon` | Daftar Pokemon milik (filter: ⭐ Rarity, 📊 Level, 🧬 IV, 🕒 Terbaru) |
| `/pokemon <nomor>` | Detail Pokemon (stats, IV, move, nature, EXP bar) + tombol Evolusi |
| `/renamepokemon <no> <nama>` | Ganti nickname Pokemon |
| `/favorite <no>` | Toggle favorit Pokemon |
| `/release <no>` | Lepas Pokemon (ada konfirmasi) |

### ⚔️ Battle & Gameplay
| Perintah | Fungsi |
|---|---|
| `/battle` | Battle lawan Pokemon liar atau PvP |
| `/setbattle <no>` | Set Pokemon aktif untuk battle (tersimpan permanen) |
| `/heal` | Sembuhkan Pokemon (pakai item inventori dulu, lalu koin) |
| `/hint` | Petunjuk nama Pokemon yang sedang spawn |
| `/daily` | Klaim hadiah harian (300💰, 5💎, 100 EXP) |
| `/quest` | Lihat quest harian/mingguan aktif |
| `/claim` | Klaim reward quest yang selesai |

### 🛒 Ekonomi
| Perintah | Fungsi |
|---|---|
| `/shop` | Buka toko interaktif |
| `/buy <item> <qty>` | Beli item |
| `/sell <item> <qty>` | Jual item (harga 50% dari beli) |

### 🏰 Guild
| Perintah | Fungsi |
|---|---|
| `/guild` | Info guild saat ini |
| `/guildcreate <nama>` | Buat guild baru (biaya default: 2.000💰) |
| `/guildjoin <nama>` | Bergabung ke guild |
| `/guildleave` | Keluar dari guild |
| `/guildlist` | Lihat semua guild |

### 🎉 Event
| Perintah | Fungsi |
|---|---|
| `/eventstatus` | Lihat event aktif & sisa waktu |
| `/eventlist` | Katalog semua event yang tersedia |

---

## 👑 Panel Owner (`/owner`)

Akses dengan `/owner` — semua kontrol lewat tombol inline, tidak perlu hafal perintah.

### 📊 Statistik
Menampilkan total user, Pokemon, grup, spawn aktif, event, maintenance, shiny rate, alpha rate.

### 👥 User Management
| Tombol | Fungsi |
|---|---|
| 🔍 Info User | Cek detail user berdasarkan user_id |
| 🚫 Ban User | Ban user dengan alasan |
| ✅ Unban User | Unban user |
| 📊 Set Level | Set level user |
| 👑 Jadikan Admin | Promosi ke admin |
| ❌ Hapus Admin | Cabut status admin |
| 🔄 Reset Data User | Reset stats + hapus Pokemon, akun tetap ada |
| 💣 Hapus User dari DB | **Hapus permanen** dari database (Pokemon, guild, battle records, semua) |

### 🎒 Pokemon Management
| Tombol | Fungsi |
|---|---|
| 🎁 Give Pokemon | Berikan Pokemon spesifik ke user |
| 🎲 Give Random Pokemon | Berikan Pokemon acak (bisa pilih rarity) |
| 🗑️ Ambil Pokemon | Hapus Pokemon dari koleksi user |
| ✏️ Edit Pokemon | Edit stat Pokemon user (level, HP, IV, shiny, dll) |
| 🔄 Reset Pokemon | Hapus semua Pokemon milik user |

### 💰 Economy Management
| Tombol | Fungsi |
|---|---|
| 💰 Give Coins ke User | Tambah koin ke satu user |
| 💎 Give Gems ke User | Tambah gems ke satu user |
| ⭐ Give EXP ke User | Tambah EXP ke satu user |
| 🎯 Set Coins User | Set koin user ke angka tertentu |
| 🎁 Give Coins Semua | Tambah koin ke semua user |
| 💎 Give Gems Semua | Tambah gems ke semua user |
| 🎒 Give Item ke User | Berikan item ke user |

### 🌿 Spawn Control
| Tombol | Fungsi |
|---|---|
| 🌿 Spawn di Chat Ini | Paksa spawn di grup saat ini |
| 🌐 Spawn di Semua Group | Paksa spawn di semua grup |
| 🌟 Spawn Legendary | Spawn Legendary di chat ini |
| ✨ Spawn Mythical | Spawn Mythical |
| 🔮 Spawn UB | Spawn Ultra Beast |
| 💜 Spawn Epic | Spawn Epic |
| 🧹 Clear Semua Spawn | Hapus semua spawn aktif |
| ⏱️ Set Spawn Rate | Set interval spawn (tersimpan permanen) |

### 🎉 Event Management
| Tombol | Fungsi |
|---|---|
| Pilih Event | Start event dari katalog (Shiny Festival, Legendary Hour, dll) |
| ⏹️ Stop Event | Hentikan event aktif |
| 📜 Riwayat | Lihat 10 event terakhir |

> Saat event start/stop, notifikasi dikirim otomatis ke **semua user** dan **semua grup**.

### 🛒 Harga Shop
Edit harga tiap item di toko secara real-time, atau reset ke harga default.

### 📢 Broadcast
| Tombol | Fungsi |
|---|---|
| 👤 Broadcast ke Semua User | Kirim pesan ke semua personal chat |
| 💬 Broadcast ke Semua Grup | Kirim pesan ke semua grup terdaftar |
| 📣 Broadcast Semua (User+Grup) | Kirim ke personal chat + semua grup sekaligus |
| 🎯 Kirim ke Satu Grup | Kirim ke satu grup tertentu (pakai chat_id) |

### ⚙️ System Settings
| Pengaturan | Default | Keterangan |
|---|---|---|
| 🔧 Maintenance Mode | OFF | Toggle ON/OFF |
| ✨ Shiny Rate | 0.002 (0.2%) | Peluang Pokemon shiny |
| 👑 Alpha Rate | 0.005 (0.5%) | Peluang Pokemon alpha |
| ⏱️ Spawn Interval | 15 menit | Jeda antar spawn — **tersimpan permanen** |
| ⚔️ Battle Difficulty | normal | easy / normal / hard / brutal |
| 💊 Heal Cost | 50💰 | Biaya /heal pakai koin |
| 🏰 Guild Cost | 2.000💰 | Biaya buat guild |

### 📋 Logs
Tampilkan 30 baris log terakhir dari file log bot.

---

## 🔧 Perintah Owner via Slash (Legacy)

> Semua fungsi ini sudah ada di owner panel. Perintah slash tetap berfungsi sebagai alternatif.

| Perintah | Fungsi |
|---|---|
| `/givepokemon <user_id> <nama>` | Berikan Pokemon |
| `/owban <user_id>` | Ban user |
| `/owunban <user_id>` | Unban user |
| `/owspawn [rarity]` | Paksa spawn |
| `/maintenance` | Toggle maintenance |
| `/setlevel <user_id> <level>` | Set level user |
| `/setspawnrate <menit>` | Set interval spawn |
| `/setbattledifficulty <level>` | Set difficulty battle |
| `/sethealcost <koin>` | Set harga heal |
| `/setguildcost <koin>` | Set biaya buat guild |
| `/setshinyrate <rate>` | Set shiny rate |
| `/setalpha <rate>` | Set alpha rate |
| `/broadcast <pesan>` | Broadcast ke semua user |

---

## 🎯 Sistem Game

### Spawn Pokemon
- Otomatis setiap **N menit** (default 15, bisa diubah) di semua grup terdaftar
- Player menangkap dengan **mengetik nama Pokemon**
- Timeout: jika tidak ada yang menangkap dalam 5 menit, Pokemon kabur
- Peluang Shiny: **0.2%** | Alpha: **0.5%**

### Rarity & Spawn Rate
| Rarity | Emoji | Peluang |
|---|---|---|
| Common | ⬜ | ~50% |
| Uncommon | 🟩 | ~25% |
| Rare | 🔵 | ~13% |
| Epic | 💜 | ~7% |
| Legendary | 🌟 | ~3% |
| Mythical | ✨ | ~1.5% |
| Ultra Beast | 🔮 | ~0.5% |

### Battle System
- Turn-based dengan move set, type effectiveness (bagan tipe lengkap)
- Stat dihitung dari base stat + IV + level + nature
- Difficulty mempengaruhi damage multiplier lawan
- EXP Pokemon hanya dari battle (bukan dari menangkap)
- EXP Trainer dari battle + menangkap

### Level & EXP
- **Trainer EXP:** `Base 100 × 1.15^level` per level naik
- **Pokemon EXP:** Skala berbeda per level
- Level naik otomatis + notifikasi

### Evolusi
- Cek syarat evolusi dari PokeAPI data
- Tombol evolusi muncul di `/pokemon <no>` jika syarat terpenuhi
- Stats & sprite ter-update setelah evolusi

### Weather System
- Rotasi otomatis setiap 2 jam
- Cuaca: sunny, rainy, cloudy, dll
- Mempengaruhi tipe Pokemon yang spawn

### Ekonomi
- **Koin 💰** — mata uang utama (catch, battle, daily, quest)
- **Gems 💎** — mata uang premium
- Shop: Pokeball, Great Ball, Ultra Ball, Master Ball, Potion, Super Potion, Max Potion, dll
- Harga shop bisa diubah owner kapan saja

### Heal System
Urutan prioritas saat `/heal`:
1. **Max Potion** dari inventori (heal penuh)
2. **Super Potion** dari inventori (heal lebih banyak)
3. **Potion** dari inventori (heal sedikit)
4. **Koin** (jika inventori kosong, potong saldo sesuai `heal_cost`)

### Guild System
- Buat guild dengan biaya (default 2.000💰)
- Max member per guild: 20
- Guild punya level, koin, total battle
- Leader tidak bisa keluar sebelum transfer ownership
- Jika owner di-delete dari DB → otomatis transfer ke member lain atau guild dibubarkan

---

## 🗄️ Struktur Database

| Tabel | Isi |
|---|---|
| `users` | Data trainer (level, koin, gems, inventory, dll) |
| `pokemon` | Semua Pokemon yang dimiliki player |
| `guilds` | Data guild |
| `battles` | Riwayat battle |
| `marketplace` | Listing jual-beli Pokemon |
| `achievements` | Achievement yang di-unlock user |
| `economy_logs` | Log transaksi ekonomi |
| `active_spawns` | Spawn aktif saat ini di tiap grup |
| `registered_groups` | Grup yang terdaftar di bot |
| `bot_settings` | Konfigurasi bot (spawn interval, rates, biaya, dll) |

### Setting yang Tersimpan di `bot_settings`
| Key | Keterangan |
|---|---|
| `spawn_interval` | Interval spawn (menit) |
| `battle_difficulty` | easy/normal/hard/brutal |
| `heal_cost` | Biaya /heal pakai koin |
| `guild_create_cost` | Biaya buat guild |
| `btl_{user_id}` | Pokemon aktif untuk battle per user |
| `shop_{item}` | Harga item di toko |

---

## 📁 Struktur File Penting

```
pokemon-bot/
├── main.py                    # Entry point, registrasi semua handler
├── config.py                  # Konfigurasi global (rates, owner IDs, dll)
├── database/
│   ├── models.py              # ORM models SQLAlchemy
│   └── engine.py              # Session, get_setting, set_setting
├── handlers/
│   ├── owner_panel.py         # Panel owner (inline keyboard, semua aksi)
│   ├── owner.py               # Perintah slash owner legacy
│   ├── battle.py              # Battle system, heal, setbattle
│   ├── mypokemon.py           # Koleksi Pokemon, evolve, detail
│   ├── guild.py               # Semua fungsi guild
│   └── ...                    # Handler lainnya
├── systems/
│   ├── level_system.py        # EXP trainer & Pokemon, level up
│   ├── evolution_system.py    # Cek & proses evolusi
│   ├── event_system.py        # Manajemen event global
│   ├── spawn_system.py        # Logika spawn
│   └── shop_config.py         # Override harga shop
└── scheduler/
    └── tasks.py               # Spawn job, timeout, weather rotation
```
