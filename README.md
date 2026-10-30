# Midea M-Thermal šilumos siurblys – Home Assistant integracija (Modbus / Elfin EW11)

[English below](#english)

Home Assistant (HACS) integracija Midea M-Thermal (Arctic R32 / R290, pvz. **MHA-V6W/D2N8-B2 + HBT-A100/190CDS90GN8-B2**, 6 kW su 190 l boileriu) šilumos
siurbliams, prijungtiems per **Elfin EW11** (WiFi ↔ RS-485) šliuzą. Integracija skaito ir rašo
**visus** laidinio valdiklio Modbus registrus (0–22, 100–199, 200–290) ir sukuria apie 280 entity:

| Platforma | Kas tai | Kiekis |
|---|---|---|
| `climate` | Zona 1, Zona 2, kambario termostatas (režimas, užduota temperatūra, įjungimas) | 3 |
| `water_heater` | Karštas vanduo (DHW): užduota T5s, bako T5, priverstinis režimas | 1 |
| `sensor` | Visos temperatūros, slėgiai, srovė/įtampa, dažnis, srautas, galia, COP/SCOP, energijos skaitikliai, klaidos kodai su tekstu, versijos | 112 |
| `binary_sensor` | Būsenos bitai: atšildymas, siurbliai, vožtuvai, šildytuvai IBH/TBH/AHS, kompresorius, gedimas | 42 |
| `switch` | Zonų/DHW maitinimas, tylus režimas, ECO, klimato kreivė, funkcijų įjungimai (reg. 5, 10, 210, 211) | 39 |
| `select` | Režimas (auto/vėsinimas/šildymas), tylaus režimo lygis, kreivės 1–9, priverstinis DHW/TBH/IBH, šildymo prietaisų tipai | 12 |
| `number` | Visi montuotojo parametrai (209–290): kreivių taškai, T4 ribos, delta T, užlaikymai, galios apribojimas… | 72 |

Papildomai: paslaugos `midea_mthermal.read_register` / `midea_mthermal.write_register` bet kuriam
registrui, diagnostikos failas su visais registrais, vertimai LT/EN. Integracija turi savo piktogramą
(`brand/` katalogas, HA ≥ 2026.3), todėl HACS ir *Įrenginiai ir paslaugos* ją rodo be brands PR.

Entity, kurių jūsų įrenginys neturi (DHW, 2 zona, saulės kolektorius, IBH/TBH ir pan.), sukuriamos,
bet **išjungtos pagal nutylėjimą** – integracija tai nustato iš registrų 210/211/198. Įjungti galima
per *Nustatymai → Įrenginiai → Midea → entity → įjungti*.

Nereikia jokių papildomų Python paketų (savas Modbus TCP klientas), todėl nekonfliktuoja su HA
`pymodbus` versija.

## 1. Aparatūra

### Patikrinta su

| Dalis | Modelis |
|---|---|
| Lauko blokas | **Midea MHA-V6W/D2N8-B2** (M-Thermal Arctic split, 6.2 kW, R32) |
| Vidinis blokas | **Midea HBT-A100/190CDS90GN8-B2** (hidromodulis su integruotu 190 l boileriu) |
| Laidinis valdiklis | **KJRH-120L2** (Clivet / Midea, 12 V DC), Modbus protokolas V4.1 |
| Šliuzas | **Elfin EW11** (Hi-Flying, RS-485 ↔ WiFi), maitinamas iš valdiklio 12 V |
| Home Assistant | 2026.10 (HA OS virtualioje mašinoje, Proxmox) |

Registrų žemėlapis sutampa su [10 kW Arctic R290 (protokolas V4.6)](https://github.com/mkroiss/midea-thermal-artic-r290-modbus),
tad turėtų tikti visai M-Thermal (Arctic / Mono / Split) serijai su tuo pačiu laidiniu valdikliu.
Jei jūsų modelis veikia, parašykite issue – papildysiu lentelę.

### Pajungimas

```
Šilumos siurblys (laidinis valdiklis, RS-485 H1/H2) → Elfin EW11 → WiFi → Home Assistant
```

Laidinio valdiklio galinėje pusėje yra 6 gnybtai (nuotrauka žemiau). EW11 jungiamas prie
**valdiklio**, ne prie lauko bloko; maitinimą EW11 gali imti iš tų pačių valdiklio gnybtų A/B
(12 V DC, EW11 priima 5–18 V).

| Valdiklio gnybtas | Paskirtis | EW11 (RJ45 kontaktas) |
|---|---|---|
| **H1** | RS-485 A+ | **A+** (5) |
| **H2** | RS-485 B− | **B−** (6) |
| **E_H** | RS-485 GND | GND (8), nebūtina |
| **A** | +12 V DC | VCC (7), jei EW11 maitinate iš valdiklio |
| **B** | GND | GND (8) |

Jei ryšio nėra – sukeiskite A/B. EW11 LED *Active* turi mirksėti kas apklausą (kas 30 s).

| Valdiklio galas | EW11 RJ45 pinout |
|---|---|
| ![Laidinio valdiklio gnybtai](docs/images/wired_controller_back.jpg) | ![EW11 RJ45 kontaktai](docs/images/ew11_rj45_pinout.jpg) |

* Modbus adresas nustatomas valdiklyje: *FOR SERVICEMAN → HMI address for BMS*. Numatytasis **1**.
* Tuo pačiu metu prie EW11 gali būti prisijungęs tik vienas Modbus klientas.

### EW11 nustatymai

Prisijunkite prie EW11 WiFi tinklo (AP režimas) ir atidarykite `http://10.10.100.254`
(admin / admin). Nustatymai, su kuriais patikrinta:

| System | Reikšmė |
|---|---|
| WiFi mode | **AP+STA** (arba STA) |
| STA SSID / KEY | namų WiFi pavadinimas ir slaptažodis |
| IP | rezervuokite EW11 IP maršrutizatoriuje (DHCP reservation) |

| Serial Port | Reikšmė |
|---|---|
| Baud rate / Data bits / Parity / Stop bits | **9600 / 8 / None / 1** |
| Flow control | Half Duplex |
| Buffer size / Gap time | 512 / 50 ms |
| **Protocol** | **Modbus** (EW11 verčia Modbus TCP ↔ RTU) |
| CLI serial string / Waiting time | `+++` / 300 (numatytieji) |

| Communication | Reikšmė |
|---|---|
| Name | netp |
| Protocol | **TCP Server** |
| Local Port | **8899** |
| Buffer Size | 512 |
| Keep Alive / Timeout | 60 s / 0 s |
| Max Accept | 3 |
| Security | Disable |
| Route | UART |

Jei EW11 paliktas *Protocol = None* (transparent TCP), integracijoje pasirinkite protokolą
**Modbus RTU over TCP** – veiks ir taip.

### Proxmox VM

HA virtualios mašinos tinklo plokštė turi būti *bridged* (vmbr0) tame pačiame LAN kaip EW11 –
jokių papildomų nustatymų nereikia. Patikrinti iš HA (*Terminal* add-on):
`nc -zv <EW11_IP> 8899`.

## 2. Diegimas

### A. Per HACS (rekomenduojama)

1. HACS → ⋮ → **Custom repositories** → įklijuokite `https://github.com/spaklius/midea-mthermal-modbus`,
   tipas **Integration** → Add.
2. HACS → ieškoti „Midea M-Thermal“ → **Download** → perkraukite Home Assistant.

### B. Rankiniu būdu

Nukopijuokite `custom_components/midea_mthermal` į HA konfigūracijos katalogą
(`/config/custom_components/midea_mthermal`, pvz. per Samba arba SSH add-on) ir perkraukite HA.

### C. Konfigūravimas

*Nustatymai → Įrenginiai ir paslaugos → Pridėti integraciją → „Midea M-Thermal“*:

| Laukas | Reikšmė |
|---|---|
| Šliuzo IP | EW11 IP adresas |
| TCP prievadas | 8899 |
| Modbus adresas | 1 (arba kaip valdiklyje) |
| Protokolas | Modbus TCP (EW11 Protocol = Modbus) |
| Apklausos intervalas | 30 s |

Integracija prisijungia, nuskaito protokolo versiją (reg. 187) ir galią (reg. 123). Parametrų
registrai 200–290 skaitomi rečiau (numatyta kas 5 min, keičiama per *Konfigūruoti*), nes dauguma
valdiklių juos leidžia skaityti tik po vieną.

## 3. Naudojimas

* **`climate.<pavadinimas>_zone_1`** – pagrindinis valdymas: režimai *off / heat / cool / auto*
  (cool/auto rodomi tik jei vėsinimas įjungtas reg. 210 bit 9 – jungiklis *Cooling function*),
  užduota vandens temperatūra (reg. 2, ribos iš 201–204 pagal aktyvų režimą), veiksmas
  *heating / cooling / idle / defrosting*.
* **Režimo pakeitimas** veikia visoms zonoms kartu (reg. 1 bendras).
* **Klimato kreivė**: jungiklis *Climate curve zone 1* + pasirinkimas *Climate curve zone 1* (1–9;
  9 = sava kreivė, taškai – `number.*heating_custom_curve*`).
* **Energija**: `sensor.*_total_energy_consumption` (kWh, total_increasing) tinka HA *Energy*
  skydeliui; `*_total_heat_output` – atiduota šiluma; SCOP – `*_heating_cumulative_efficiency_scop`.
* **Klaidos**: `sensor.*_error` rodo dabartinę klaidą tekstu (pvz. „E8: Water flow failure“),
  atributuose – kodas ir reg. 188 kodas; `sensor.*_error_code_2` – antros lentelės kodas;
  `binary_sensor.*_fault` – problemai automatizuoti. Valdiklis kodą išvalo vos klaida dingsta,
  todėl `sensor.*_last_error` (diagnostika) įsimena paskutinę klaidą su atributais `since` /
  `cleared` / `active` ir išlieka po HA perkrovimo. Visų kodų lentelė – [6 skyriuje](#6-klaidų-kodai).
* **Neapdoroti registrai**: *Developer tools → Actions* → `midea_mthermal.read_register`
  (grąžina reikšmes) / `midea_mthermal.write_register`. Diagnostika (*Įrenginys → Atsisiųsti
  diagnostiką*) išsaugo visų registrų reikšmes – pridėkite ją prie klausimų/issue.

Pavyzdinis dashboard'as: [`dashboard/midea_heat_pump.yaml`](dashboard/midea_heat_pump.yaml)
(entity ID priklauso nuo pavadinimo; numatytasis „Midea Heat Pump“ → `*.midea_heat_pump_*`).

## 4. Pastabos ir prielaidos

* Registrų žemėlapis – iš Midea Modbus lentelės V4.7 ir realaus Arctic R290 10 kW dump'o
  ([mkroiss/midea-thermal-artic-r290-modbus](https://github.com/mkroiss/midea-thermal-artic-r290-modbus)).
  Kiti modeliai (pvz. R32 split MHA-V6W + HBT-A100/190, protokolas V4.1) naudoja tą patį laidinį
  valdiklį, bet kai kurie registrai gali skirtis –
  lyginkite su diagnostikos failu.
* Jei valdiklis atmeta blokinį skaitymą (Modbus klaida 2 *Illegal data address* – kai kurie
  firmware neturi dalies registrų arba riboja registrų kiekį vienoje užklausoje), integracija
  bloką dalija pusiau iki pavienių registrų, neegzistuojančius registrus įsimena ir praleidžia.
  Žurnale (INFO) parašoma, kurių registrų nėra; diagnostikoje – `unavailable_registers` ir
  `read_plan`. Tokių registrų entity lieka *unavailable*.
* Temperatūrų skiriamoji geba nustatoma iš reg. 189 bit 8 (1 °C arba 0.1 °C) automatiškai.
* Kambario užduota temperatūra (reg. 3) laikoma ×2 (pvz. 48 = 24 °C), kaip ir jos ribos 205/206.
* 0.1 °C režime zonų užduotos temperatūros (reg. 2) ir jų ribos (reg. 201–204) yra ×2
  (52 = 26 °C, 110 = 55 °C), o kreivės tikslas (reg. 136/137) ×10 – patikrinta su tikru
  MHA-V6W/D2N8-B2 (protokolas V4.1, registrų atvaizdas – `tests/fixtures/mha_v6w_v41.json`).
* Lauko bloko srovė (reg. 118) – sveiki amperai; `*_outdoor_unit_power` = srovė × įtampa.
* Protokolas senesnis nei V4.6 (reg. 187 < 46, pvz. 6 kW R32 split): slėgiai P1/P2 (reg. 116/117)
  pateikiami po 10 kPa, o P2 ir TL (reg. 191) tokiuose įrenginiuose yra pastovūs (jutiklių nėra),
  todėl sukuriami išjungti.
* T3 / TL = 65535 ir Tbt/Tsolar = 255 rodomi kaip *unknown* (jutiklio nėra), o ne −1 °C.
* Reg. 150 (šildymo galia) vėsinimo režime kai kuriuose įrenginiuose rodo 0 – naudokite
  `*_outdoor_unit_power` (srovė × įtampa).
* `number`/`switch` parametrų keitimai rašomi tiesiai į valdiklį (reg. 209+). Tai montuotojo
  nustatymai – keiskite tik žinodami, ką darote.

## 5. Kūrimas ir testai

```bash
python tools/simulator.py --port 8899 --unit 1      # šilumos siurblio simuliatorius
python tools/simulator.py --max-count 40 --without 190-199   # valdiklis su trumpesniu registrų žemėlapiu
python tools/simulator.py --image tests/fixtures/mha_v6w_v41.json   # tikro 6 kW R32 split atvaizdas
python tools/scan_registers.py --host <EW11_IP>     # visų registrų dump'as iš tikro įrenginio
pip install pytest-homeassistant-custom-component
pytest -q                                           # 21 testų: klientas, config flow, visos platformos, tikras dump'as, klaidos, piktograma
```

## 6. Klaidų kodai

Registras 124 (`sensor.*_error`). Kodai iš Midea Modbus lentelės V4.7; nežinomas skaičius rodomas
kaip „Unknown error N“. Registras 188 (`sensor.*_error_code_2`) dekoduojamas pagal antrą lentelę
(grupės po 20: A, b, C, E, F, H, L, J, n, P, r, t, U).

| Reg. 124 | Kodas | Reikšmė |
|---|---|---|
| 1 | E0 | Water flow fault (E8 displayed 3 times) |
| 2 | E1 | Phase loss or neutral/live wire reversed (three phase unit) |
| 3 | E2 | Communication fault between controller and hydraulic module |
| 4 | E3 | Final outlet water temperature sensor (T1) fault |
| 5 | E4 | Water tank temperature sensor (T5) fault |
| 6 | E5 | Condenser outlet refrigerant temperature sensor (T3) fault |
| 7 | E6 | Ambient temperature sensor (T4) fault |
| 8 | E7 | Buffer tank upper temperature sensor (Tbt1) fault |
| 9 | E8 | Water flow failure |
| 10 | E9 | Suction temperature sensor (Th) fault |
| 11 | EA | Discharge temperature sensor (Tp) fault |
| 12 | Eb | Solar temperature sensor (Tsolar) fault |
| 13 | Ec | Buffer tank lower temperature sensor (Tbt2) fault |
| 14 | Ed | Inlet water temperature sensor (Tw_in) malfunction |
| 15 | EE | Hydraulic module EEPROM failure |
| 20 | P0 | Low pressure switch protection |
| 21 | P1 | High pressure switch protection |
| 23 | P3 | Compressor overcurrent protection |
| 24 | P4 | High discharge temperature protection |
| 25 | P5 | |Tw_out - Tw_in| too big protection |
| 26 | P6 | Inverter module protection |
| 31 | Pb | Anti-freeze mode |
| 33 | Pd | High temperature protection of condenser refrigerant outlet |
| 38 | PP | Tw_out - Tw_in unusual protection |
| 39 | H0 | Communication fault between PCB B and hydraulic module main board |
| 40 | H1 | Communication fault between inverter PCB A and main control PCB B |
| 41 | H2 | Refrigerant liquid temperature sensor (T2) fault |
| 42 | H3 | Refrigerant gas temperature sensor (T2B) fault |
| 43 | H4 | Three times P6 (L0/L1) protection |
| 44 | H5 | Room temperature sensor (Ta) fault |
| 45 | H6 | DC fan motor fault |
| 46 | H7 | Voltage protection |
| 47 | H8 | Pressure sensor fault |
| 48 | H9 | Zone 2 outlet water temperature sensor (Tw2) fault |
| 49 | HA | Outlet water temperature sensor (Tw_out) fault |
| 50 | Hb | 3 times PP protection and Tw_out < 7 C |
| 52 | Hd | Communication fault between parallel hydraulic modules |
| 53 | HE | Communication error between main board and thermostat transfer board |
| 54 | HF | Inverter module board EEPROM fault |
| 55 | HH | H6 displayed 10 times in 2 hours |
| 57 | HP | Low pressure protection (Pe < 0.6) occurred 3 times in 1 hour |
| 65 | C7 | Transducer module temperature too high protection |
| 112 | bH | PED PCB fault |
| 116 | F1 | Low DC bus voltage protection |
| 134 | L0 | Module protection |
| 135 | L1 | DC bus low voltage protection |
| 136 | L2 | DC bus high voltage protection |
| 138 | L4 | MCE fault |
| 139 | L5 | Zero speed protection |
| 141 | L7 | Phase sequence fault |
| 142 | L8 | Speed difference > 15 Hz between front and back clock |
| 143 | L9 | Speed difference > 15 Hz between real and set speed |

---

## English

Home Assistant (HACS) integration for Midea M-Thermal heat pumps (Arctic R32 / R290, e.g. MHA-V6W/D2N8-B2 + HBT-A100/190 hydro-tank)
connected through an Elfin EW11 WiFi-to-RS-485 gateway. It reads and writes every Modbus register
of the wired controller (0-22, 100-199, 200-290) and creates ~280 entities: 3 climate (zone 1,
zone 2, room thermostat), 1 water heater (DHW), 112 sensors, 42 binary sensors, 39 switches,
12 selects and 72 numbers (installer parameters), plus `read_register` / `write_register`
services and a diagnostics dump. No extra Python packages (own Modbus TCP / RTU-over-TCP client).

**Tested with:** Midea M-Thermal Arctic split MHA-V6W/D2N8-B2 (6.2 kW, R32) + HBT-A100/190CDS90GN8-B2
hydro-tank (190 l DHW), wired controller KJRH-120L2 (Clivet/Midea, protocol V4.1); the register map
is the same as the 10 kW Arctic R290 (V4.6), so the whole M-Thermal family should work.

**Hardware:** wire the EW11 to the back of the wired controller: H1 → A+, H2 → B−, optionally
E_H → GND; the EW11 can be powered from the controller's A (+12 V) / B (GND) terminals (photos in
`docs/images/`). EW11 settings: serial 9600 8N1, half duplex, *Protocol = Modbus*, TCP server port
8899, WiFi AP+STA with a reserved IP. Modbus address = *HMI address for BMS* (default 1).

**Install:** add `https://github.com/spaklius/midea-mthermal-modbus` as a HACS custom repository (type Integration) and download it,
or copy `custom_components/midea_mthermal` to `/config/custom_components/`. Then *Settings →
Devices & services → Add integration → Midea M-Thermal* and enter the EW11 IP, port 8899 and
the Modbus address. If the EW11 is in transparent TCP mode choose *Modbus RTU over TCP*.

**Notes:** optional subsystems (DHW, zone 2, solar, IBH/TBH/AHS…) are created disabled when the
controller reports them absent; registers 200-290 are polled every 5 minutes (configurable) and
read one by one when the firmware rejects bulk reads; any block the controller rejects
(exception 2/3) is bisected down to single registers and the missing ones are skipped (see
`unavailable_registers` / `read_plan` in diagnostics); temperature resolution follows register 189
bit 8; register 3 (room setpoint) is treated as ×2; 65535/255 on sensors that are not fitted show
as unknown. Setting limits for the zone setpoint are taken from registers 201-204 (×2 in 0.1 °C
mode, like register 2). Decoding is verified against a real MHA-V6W/D2N8-B2 image (protocol V4.1,
`tests/fixtures/mha_v6w_v41.json`, also usable with `tools/simulator.py --image`).

**Develop/test:** `python tools/simulator.py`, `python tools/scan_registers.py --host <ip>`,
`pip install pytest-homeassistant-custom-component && pytest -q`.

Register map and field notes: [mkroiss/midea-thermal-artic-r290-modbus](https://github.com/mkroiss/midea-thermal-artic-r290-modbus). MIT license.
