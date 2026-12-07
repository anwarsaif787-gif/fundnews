"""Extra publishers, from the list of sources another news site (FundOpsHQ) credited in the last 30 days.

We only have each publisher's name, not a feed address, so Google News lists their recent
headlines. Several sites share one search to keep the number of requests small.
Some domains below are best guesses. The staff page /test-feeds/ shows which searches return items.
"""

# Finance and private markets publications: every story they publish is considered.
NICHE = [
    ('ABF Journal', 'abfjournal.com'), ('Africa Private Equity News', 'africaprivateequitynews.com'),
    ('Agri Investor', 'agriinvestor.com'), ('Alternatives Watch', 'alternativeswatch.com'),
    ('AMWatch', 'amwatch.com'), ('Asset Servicing Times', 'assetservicingtimes.com'),
    ('BeBeez International', 'bebeez.eu'), ('capital-riesgo.es', 'capital-riesgo.es'),
    ('Chief Investment Officer', 'ai-cio.com'), ('Citywire', 'citywire.com'), ('Dealroom', 'dealroom.co'),
    ('Fund Selector Asia', 'fundselectorasia.com'), ('Global Venturing', 'globalventuring.com'),
    ('HedgeCo', 'hedgeco.net'), ('Idéal Investisseur', 'ideal-investisseur.fr'),
    ('Investment Week', 'investmentweek.co.uk'), ('Investors in Healthcare', 'investorsinhealthcare.com'),
    ('IO+', 'ioplus.nl'), ('IPE Real Assets', 'ipe-realassets.com'), ('IREI', 'irei.com'),
    ('KED Global', 'kedglobal.com'), ('Mingtiandi', 'mingtiandi.com'),
    ('New Private Markets', 'newprivatemarkets.com'), ('PEI Secondaries Investor', 'secondariesinvestor.com'),
    ('Pensions Expert', 'pensions-expert.com'), ('Private Funds CFO', 'privatefundscfo.com'),
    ('SecondaryLink', 'secondarylink.com'), ('Sovereign Wealth Fund Institute', 'swfinstitute.org'),
    ('Tech Funding News', 'techfundingnews.com'), ('The Secondary Brief', 'thesecondarybrief.com'),
    ('The Drawdown', 'thedrawdown.com'), ('The TRADE', 'thetradenews.com'),
    ('Wealth Briefing', 'wealthbriefing.com'), ('Wealth Management', 'wealthmanagement.com'),
    ('RankiaPro', 'rankiapro.com'), ('Pam Insight', 'pam-insight.com'), ('Markets Group', 'marketsgroup.org'),
    ('Leaders League', 'leadersleague.com'), ('Legal Desire', 'legaldesire.com'),
    ('The Global Legal Post', 'globallegalpost.com'), ('Commercial Observer', 'commercialobserver.com'),
    ('EdgeProp', 'edgeprop.sg'), ('Green Street News', 'greenstreetnews.com'), ('Property Week', 'propertyweek.com'),
    ('Moneycontrol', 'moneycontrol.com'), ('VCCircle', 'vccircle.com'), ('Cafemutual', 'cafemutual.com'),
    ('Indian Startup Times', 'indianstartuptimes.com'), ('EquityBulls', 'equitybulls.com'),
    ('Kalkine India', 'kalkinemedia.com'), ('KNN India', 'knnindia.co.in'),
    ('Business Standard', 'business-standard.com'), ('The Economic Times', 'economictimes.indiatimes.com'),
    ('The Financial Express', 'financialexpress.com'), ('Fortune India', 'fortuneindia.com'),
    ('CNBC TV18', 'cnbctv18.com'), ('Briefs Finance', 'briefsfinance.com'), ('FIN News', 'finnews.com'),
]

# General business, tech, legal and industry sites: only their private markets stories.
GENERAL = [
    ('3News', '3news.com'), ('Ada Derana Biz English', 'bizenglish.adaderana.lk'), ('AFR', 'afr.com'),
    ('Africa Sustainability Matters', 'africasustainabilitymatters.com'), ('AI Insider', 'theaiinsider.tech'),
    ('Aju Press', 'ajupress.com'), ('Altcoin Buzz', 'altcoinbuzz.io'), ('Argaam', 'argaam.com'),
    ('Artificial Lawyer', 'artificiallawyer.com'), ('Asian Legal Business', 'legalbusinessonline.com'),
    ('Asian Power', 'asian-power.com'), ('Atalayar', 'atalayar.com'), ('Autocar Professional', 'autocarpro.com'),
    ('Banking Dive', 'bankingdive.com'), ('Benzinga', 'benzinga.com'), ('billionaires.africa', 'billionaires.africa'),
    ('Bizna Kenya', 'biznakenya.com'), ('Business Wire', 'businesswire.com'), ('BusinessCloud', 'businesscloud.co.uk'),
    ('BW Disrupt', 'bwdisrupt.businessworld.in'), ('Canada Infrastructure Bank', 'cib-bic.ca'),
    ('Canadian Manufacturing', 'canadianmanufacturing.com'), ('CFOtech Australia', 'cfotech.com.au'),
    ('Chainwire', 'chainwire.org'), ('Channel Eye', 'channeleye.media'), ('citybiz', 'citybiz.co'),
    ('Clearlake Capital', 'clearlake.com'), ('connectmoney.com', 'connectmoney.com'),
    ("Crain's Cleveland", 'crainscleveland.com'), ('Crypto Briefing', 'cryptobriefing.com'),
    ('cryptonews.net', 'cryptonews.net'), ('CVC Capital Partners', 'cvc.com'),
    ('Data Center Dynamics', 'datacenterdynamics.com'), ('Disrupt Africa', 'disrupt-africa.com'),
    ('EIN Presswire', 'einpresswire.com'), ('Energy News Network', 'energynewsnetwork.com'),
    ('energy-storage.news', 'energy-storage.news'), ('Engineering News', 'engineeringnews.co.za'),
    ('ESG Today', 'esgtoday.com'), ('ET Entrepreneur', 'entrepreneur.economictimes.indiatimes.com'),
    ('EUROMETAL', 'eurometal.net'), ('FF News', 'ffnews.com'), ('finance.biggo.com', 'finance.biggo.com'),
    ('Fortune', 'fortune.com'), ('Free Press Kashmir', 'freepresskashmir.news'), ('FWDStart', 'fwdstart.me'),
    ('GlobeNewswire', 'globenewswire.com'), ('Globes', 'globes.co.il'), ('GMK Center', 'gmk.center'),
    ('grafa.com', 'grafa.com'), ('HackerNoon', 'hackernoon.com'), ('Hamilton Locke', 'hamiltonlocke.com.au'),
    ('INDIA New England News', 'indne.com'), ('Indian Infrastructure Magazine', 'indianinfrastructure.com'),
    ('Innovation Village', 'innovation-village.com'), ('Inside Housing', 'insidehousing.co.uk'),
    ('Inside Self-Storage', 'insideselfstorage.com'), ('investing.com', 'investing.com'),
    ('Israel Defense', 'israeldefense.co.il'), ('jawlah.co', 'jawlah.co'), ('kenyans.co.ke', 'kenyans.co.ke'),
    ('Kyiv Post', 'kyivpost.com'), ('Launch Base Africa', 'launchbaseafrica.com'), ('Law360', 'law360.com'),
    ('Luxembourg Times', 'luxtimes.lu'), ('marketscreener.com', 'marketscreener.com'),
    ('MarketWatch', 'marketwatch.com'), ('McGuireWoods', 'mcguirewoods.com'),
    ('Mexico Business News', 'mexicobusiness.news'), ('mezha.net', 'mezha.net'), ('Mjengo Hub', 'mjengohub.com'),
    ('MobiHealthNews', 'mobihealthnews.com'), ('Moomoo', 'moomoo.com'), ('Morningstar', 'morningstar.com'),
    ('mpamag.com', 'mpamag.com'), ('mvapulse.com', 'mvapulse.com'), ('n24.com.tr', 'n24.com.tr'),
    ('NextBillion', 'nextbillion.net'), ('Non-Billable', 'nonbillable.com'), ('nyc.gov', 'nyc.gov'),
    ('Porsche Newsroom', 'newsroom.porsche.com'), ('PR Newswire', 'prnewswire.com'),
    ('PRESS Insider', 'pressinsider.com'), ('Professional Carwashing & Detailing', 'carwash.com'),
    ('Quantisnow', 'quantisnow.com'), ('Quartz', 'qz.com'), ('Ratopati', 'ratopati.com'),
    ('Refresh Miami', 'refreshmiami.com'), ('Renewables Now', 'renewablesnow.com'),
    ('Resilience Media', 'resiliencemedia.co'), ('Saur Energy', 'saurenergy.com'),
    ('Serrari Group', 'serrarigroup.com'), ('Siliconindia', 'siliconindia.com'), ('SRN News', 'srnnews.com'),
    ('streamlinefeed.co.ke', 'streamlinefeed.co.ke'), ('STT Info', 'sttinfo.fi'), ('Tech in Asia', 'techinasia.com'),
    ('TechCrunch', 'techcrunch.com'), ('Tectonic Defense', 'tectonicdefense.com'), ('The Block', 'theblock.co'),
    ('The Business Journals', 'bizjournals.com'), ('The Defiant', 'thedefiant.io'),
    ('The Edge Singapore', 'theedgesingapore.com'), ('The Farsight Nepal', 'thefarsight.com'),
    ('The Korea Herald', 'koreaherald.com'), ('The Kyiv Independent', 'kyivindependent.com'),
    ('The Next Web', 'thenextweb.com'), ('The Recursive', 'therecursive.com'), ('thebusinessdesk.com', 'thebusinessdesk.com'),
    ('thewire.in', 'thewire.in'), ('TNGlobal', 'tnglobal.com'), ('Tufts Now', 'now.tufts.edu'),
    ('Unmanned Airspace', 'unmannedairspace.info'), ('Vattenfall', 'group.vattenfall.com'),
    ('Ventureburn', 'ventureburn.com'), ('Via Satellite', 'satellitetoday.com'),
    ('Yahoo Finance', 'finance.yahoo.com'), ('Yahoo Finance Canada', 'ca.finance.yahoo.com'),
]

# Law firm alerts are published through JD Supra (Ashurst, Eversheds, Faegre Drinker, Fried Frank,
# Groom, Haynes Boone, King & Spalding, Maynard Nexsen, Moore & Van Allen, Morgan Lewis,
# Pillsbury, Proskauer, Seward & Kissel, Troutman Pepper Locke).
JDSUPRA = 'jdsupra.com'

# India-focused publishers that were blocked before. This list is now allowed, so they are no
# longer blocked. (See INDIA_PUBLISHERS in services.py.)
UNBLOCK = []  # India-focused publishers are blocked again: the site does not carry Indian news.

# Investment managers' own newsrooms (the 100 managers in the PMW tracker). Google News lists the
# stories it has indexed from each firm's website. Firms whose websites cover many other things
# are in MANAGERS_BROAD and only show private markets stories.
MANAGERS = [
    ('Blackstone', 'blackstone.com'), ('KKR', 'kkr.com'), ('EQT', 'eqtgroup.com'), ('Ares Management', 'aresmgmt.com'),
    ('The Carlyle Group', 'carlyle.com'), ('Apollo', 'apollo.com'), ('TPG', 'tpg.com'), ('CVC Capital Partners', 'cvc.com'),
    ('Blue Owl Capital', 'blueowl.com'), ('Bain Capital', 'baincapital.com'), ('Advent International', 'adventinternational.com'),
    ('Ardian', 'ardian.com'), ('Partners Group', 'partnersgroup.com'), ('General Atlantic', 'generalatlantic.com'),
    ('Warburg Pincus', 'warburgpincus.com'), ('Thoma Bravo', 'thomabravo.com'), ('Silver Lake', 'silverlake.com'),
    ('Vista Equity Partners', 'vistaequitypartners.com'), ('Hg', 'hgcapital.com'), ('Hellman & Friedman', 'hf.com'),
    ('Clayton, Dubilier & Rice', 'cdr-inc.com'), ('Clearlake Capital', 'clearlake.com'),
    ('Leonard Green & Partners', 'leonardgreen.com'), ('Veritas Capital', 'veritascapital.com'), ('TA Associates', 'ta.com'),
    ('Stone Point Capital', 'stonepoint.com'), ('Cerberus', 'cerberus.com'), ('Centerbridge Partners', 'centerbridge.com'),
    ('GTCR', 'gtcr.com'), ('Francisco Partners', 'franciscopartners.com'), ('Apax Partners', 'apax.com'),
    ('Permira', 'permira.com'), ('Cinven', 'cinven.com'), ('Bridgepoint', 'bridgepoint.eu'), ('IK Partners', 'ikpartners.com'),
    ('PAI Partners', 'paipartners.com'), ('Eurazeo', 'eurazeo.com'), ('CapVest', 'capvest.com'),
    ('HPS Investment Partners', 'hpspartners.com'), ('Oaktree', 'oaktreecapital.com'), ('Golub Capital', 'golubcapital.com'),
    ('Antares Capital', 'antares.com'), ('BlueBay', 'bluebay.com'), ('ICG', 'icgam.com'), ('Hayfin', 'hayfin.com'),
    ('Barings', 'barings.com'), ('H.I.G. Capital', 'hig.com'), ('Benefit Street Partners', 'benefitstreetpartners.com'),
    ('Monroe Capital', 'monroecap.com'), ('Churchill Asset Management', 'churchillam.com'), ('Crescent Capital', 'crescentcap.com'),
    ('Sixth Street', 'sixthstreet.com'), ('Pemberton', 'pembertonam.com'), ('Northleaf Capital', 'northleafcapital.com'),
    ('Global Infrastructure Partners', 'global-infra.com'), ('Stonepeak', 'stonepeak.com'), ('I Squared Capital', 'isquaredcapital.com'),
    ('DigitalBridge', 'digitalbridge.com'), ('IFM Investors', 'ifminvestors.com'), ('Antin', 'antin-ip.com'), ('Actis', 'act.is'),
    ('Copenhagen Infrastructure Partners', 'cip.com'), ('Energy Capital Partners', 'ecpartners.com'), ('Quinbrook', 'quinbrook.com'),
    ('Infravia', 'infraviacapital.com'), ('Basalt Infrastructure', 'basaltinfra.com'), ('Starwood Capital', 'starwoodcapital.com'),
    ('BentallGreenOak', 'bentallgreenoak.com'), ('Clarion Partners', 'clarionpartners.com'), ('HarbourVest', 'harbourvest.com'),
    ('Lexington Partners', 'lexingtonpartners.com'), ('StepStone', 'stepstonegroup.com'), ('Hamilton Lane', 'hamiltonlane.com'),
    ('Pantheon', 'pantheon.com'), ('AlpInvest', 'alpinvest.com'), ('Adams Street Partners', 'adamsstreetpartners.com'),
    ('GCM Grosvenor', 'gcmgrosvenor.com'), ('Summit Partners', 'summitpartners.com'), ('NEA', 'nea.com'),
    ('Coatue', 'coatue.com'), ('B Capital', 'bcapgroup.com'),
]
MANAGERS_BROAD = [
    ('Goldman Sachs', 'goldmansachs.com'), ('Brookfield', 'brookfield.com'), ('Macquarie', 'macquarie.com'),
    ('Hines', 'hines.com'), ('Prologis', 'prologis.com'), ('Greystar', 'greystar.com'), ('CBRE Investment Management', 'cbreim.com'),
    ('Nuveen', 'nuveen.com'), ('LaSalle Investment Management', 'lasalle.com'), ('AEW', 'aew.com'),
    ('Neuberger Berman', 'nb.com'), ('Insight Partners', 'insightpartners.com'), ('Andreessen Horowitz', 'a16z.com'),
    ('Sequoia Capital', 'sequoiacap.com'), ('General Catalyst', 'generalcatalyst.com'), ('Lightspeed', 'lsvp.com'),
    ('Bessemer Venture Partners', 'bvp.com'), ('Battery Ventures', 'battery.com'),
]


# The site does not carry Indian news or Indian sources. These sites are dropped from every list above.
INDIA_SITES = {
    'moneycontrol.com', 'vccircle.com', 'cafemutual.com', 'indianstartuptimes.com', 'equitybulls.com',
    'kalkinemedia.com', 'knnindia.co.in', 'business-standard.com', 'economictimes.indiatimes.com',
    'financialexpress.com', 'fortuneindia.com', 'cnbctv18.com', 'entrepreneur.economictimes.indiatimes.com',
    'indne.com', 'indianinfrastructure.com', 'siliconindia.com', 'bwdisrupt.businessworld.in',
    'freepresskashmir.news', 'thewire.in', 'autocarpro.com', 'saurenergy.com',
}

# Stock market news sites (share prices, analyst ratings, earnings). The site does not carry stock news.
STOCK_SITES = {
    'finance.yahoo.com', 'ca.finance.yahoo.com', 'marketwatch.com', 'benzinga.com', 'investing.com',
    'marketscreener.com', 'moomoo.com', 'quantisnow.com', 'finance.biggo.com', 'connectmoney.com',
}
STOCK_PUBLISHERS = ['Yahoo Finance', 'Yahoo Finance Canada', 'MarketWatch', 'Benzinga', 'Investing.com',
                    'MarketScreener', 'Moomoo', 'Quantisnow', 'BigGo Finance', 'finance.biggo.com', 'TradingView',
                    'Seeking Alpha', 'The Motley Fool', 'Zacks', 'Investopedia', 'Stocktwits', 'TipRanks',
                    'Barchart', 'Simply Wall St', 'GuruFocus', 'InvestorPlace', 'Nasdaq', 'Kalkine Media',
                    'connectmoney.com', 'Stockhouse', 'StreetInsider', 'Investor\'s Business Daily', 'MarketBeat']
NICHE = [x for x in NICHE if x[1] not in INDIA_SITES | STOCK_SITES]
GENERAL = [x for x in GENERAL if x[1] not in INDIA_SITES | STOCK_SITES]
