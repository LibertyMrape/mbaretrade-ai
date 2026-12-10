"""Static, plain-language app guide for the help assistant.

Public text only. It holds no brief data, no prices and no limits. The numbers here
(step numbers and the message caps) are part of the guide, so the live answer
validator allows them.
"""

from __future__ import annotations

# topic -> short answer. Keep each one short enough to read aloud.
GUIDE: dict[str, str] = {
    "overview": (
        "MbareTrade AI is a practice market. You haggle with an AI trader at a Mbare Musika stall. "
        "You type (or speak) your messages, and the AI trader answers. "
        "You can ask me how to start, how to make an offer, what a word means, or where your negotiation stands."
    ),
    "start": (
        "To start: 1. Pick a stall (the produce you want to trade). "
        "2. Choose whether the AI trader is buying or selling. You take the other side. "
        "3. Press Start haggling. The AI trader usually opens with an offer. "
        "4. Reply with your own price per unit and how many units you want."
    ),
    "counter": (
        "To make a counter-offer, send one price per unit, the currency of the stall, and a whole-number quantity. "
        "For example: For 20 pockets, I can do US$ (your price) per pocket. "
        "You can also press Counter in the quick replies and fill in your price. "
        "Be careful: the AI trader may accept your offer, and then it binds you."
    ),
    "binding": (
        "Nothing is binding until there is a clear acceptance. "
        "You accept the AI trader's current offer by sending \"I accept\" (or \"deal\"), "
        "or by repeating its exact terms back. "
        "The AI trader can also accept an offer you sent, if you stated the price, currency and quantity. "
        "Vague replies like \"ok\" or \"fine\" never bind: the trader will ask you to confirm. "
        "When a deal is made the screen shows it as agreed. Only that counts."
    ),
    "accept": (
        "To accept the AI trader's current offer, type \"I accept\" in the negotiation box and press Send, "
        "or press the I accept quick reply and then Send. It binds you to the offer on the table. "
        "I can't accept for you: only you can send that message."
    ),
    "clarify": (
        "When the AI trader asks for clarification, it did not understand your terms well enough to act on them. "
        "This happens if you gave a total instead of a price per unit, more than one price, "
        "a price with more than 2 decimal places, a different currency, or no clear quantity. "
        "Send one price per unit in the stall's currency and a whole-number quantity."
    ),
    "currency": (
        "Each stall trades in one currency: US dollars (USD, written US$) or Zimbabwe Gold (ZiG). "
        "The app never converts between USD and ZiG. A reference exchange rate may appear in the market note, "
        "but every offer must be in the stall's own currency, or the trader will ask you to restate it."
    ),
    "per_unit": (
        "Prices here are per unit. The unit is the trading size shown for the stall, "
        "such as a 15 kg pocket or a crate. "
        "The total is the price per unit times the quantity. "
        "Always give the price per unit. If you give only a total, the trader will ask you to clarify."
    ),
    "quantity": (
        "The quantity is how many units you want to trade, as a whole number (no fractions). "
        "Say it clearly with your price, for example: For 20 pockets, I can do (your price) per pocket."
    ),
    "market": (
        "The market note on the stall shows this week's usual price range at Mbare Musika. "
        "It is a guide, not a rule. The AI trader has its own private limit, which nobody can see."
    ),
    "walk_away": (
        "Walking away ends the negotiation with no deal. Nothing binds. "
        "Press Walk away in the quick replies (or say \"No deal. I am walking away.\") and send it. "
        "The AI trader may also walk away if you cannot agree. You can always start a new negotiation."
    ),
    "start_over": (
        "To start over, press New negotiation at the top of the screen, then pick a stall again. "
        "Your old negotiation stays as it was: starting a new one changes nothing in it."
    ),
    "private": (
        "I can't see the AI trader's private limit, its brief or its strategy, and nobody in the app can. "
        "I only see what you see: the stall's market note, the messages and the offers on the screen."
    ),
    "limits": (
        "Your messages to the trader can be up to 2000 characters, and questions to me up to 500. "
        "The negotiation also ends after about 40 messages."
    ),
}

_GUIDE_SN: dict[str, str] = {
    "overview": (
        "MbareTrade AI imusika wekudzidzira kutengeserana. Unotaurirana pamitengo neAI yekutengeserana pachitoro "
        "cheMbare Musika. Unonyora kana kutaura mashoko ako, AI ichikupindura. "
        "Unogona kundibvunza kuti unotanga sei, unoita sei mutengo wako, izwi rinorevei, "
        "kana kuti nhaurirano yako iripi."
    ),
    "start": (
        "Kuti utange: 1. Sarudza chitoro (zvinhu zvaunoda kutenga kana kutengesa). "
        "2. Sarudza kuti AI yekutengeserana iri kutenga here kana kutengesa; iwe unotora rimwe divi. "
        "3. Dzvanya Tanga kutaura mutengo. AI kazhinji ndiyo inotanga nemutengo. "
        "4. Pindura nemutengo wako pachinhu chimwe chete uye kuti unoda zvingani."
    ),
    "counter": (
        "Kuti upe mutengo wako, tumira mutengo mumwe chete pachinhu chimwe chete, mari yechitoro chacho, "
        "uye huwandu hwakakwana. Semuenzaniso: Pa 20 pockets, ndinogona kuita US$ (mutengo wako) papoketi. "
        "Unogonawo kushandisa bhatani re \"Dzosera mutengo\" wonyora mutengo wako. "
        "Chenjera: AI inogona kubvuma mutengo wako, zvobva zvava chibvumirano."
    ),
    "binding": (
        "Hapana chinokusunga kusvika pave nekubvumirana kwakajeka. "
        "Unobvuma mutengo weAI nekutumira \"Ndinobvuma\" kana \"I accept\", "
        "kana nekudzokorora mutengo nemashoko ayo chaivo. "
        "AI inogonawo kubvuma mutengo wako kana wataura mutengo, mari uye huwandu. "
        "Mhinduro dzisina kujeka dzakaita sekuti \"horaiti\" kana \"ok\" hadzisungi: ichakubvunza kuti usimbise. "
        "Kana dhiri raitwa, skrini rinoratidza kuti zvabvumiranwa. Izvozvo chete ndizvo zvinoverengwa."
    ),
    "accept": (
        "Kuti ubvume mutengo uripo weAI, nyora \"Ndinobvuma\" kana \"I accept\" mubhokisi "
        "renhaurirano wobva wadzvanya Tumira, kana dzvanya bhatani re \"Ndinobvuma\" wobva watumira. "
        "Izvi zvinokusunga pamutengo uripo. "
        "Ini handikwanisi kukubvumira: ndiwe wega unogona kutumira shoko iroro."
    ),
    "clarify": (
        "Kana AI ikukumbira kujekesa, haina kunyatsonzwisisa mutengo wako kuti iite chinhu nawo. "
        "Izvi zvinoitika kana wapa mari yese panzvimbo yemutengo pachinhu chimwe chete, mitengo inopfuura mumwe, "
        "mutengo une manhamba anopfuura 2 mushure mepoindi, mari isiri yechitoro, kana usina kupa huwandu hwakakwana. "
        "Tumira mutengo mumwe chete pachinhu chimwe chete nemari yechitoro uye huwandu hwakakwana."
    ),
    "currency": (
        "Chitoro chega chega chinoshandisa mari imwe chete: madhora eAmerica (USD, US$) kana Zimbabwe Gold (ZiG). "
        "App ino haimbochinjani mari pakati peUSD neZiG. Pamusoro pemusika pangaratidzwa mwero wekuchinjana, "
        "asi mutengo wega wega unofanira kunge uri mumari yechitoro chacho, "
        "zvikasadaro AI inokukumbira kudzokorora."
    ),
    "per_unit": (
        "Mitengo pano ndeyepachinhu chimwe chete. Chinhu chimwe chete ndiwo muyero wechitoro chacho, "
        "sekuti poketi ye15 kg kana kireti. Mari yese inowanikwa nekuwanza mutengo pachinhu chimwe chete nehuwandu. "
        "Gara uchipa mutengo pachinhu chimwe chete. Kana wapa mari yese chete, AI ichakukumbira kujekesa."
    ),
    "quantity": (
        "Huwandu ndihwo kuti unoda zvinhu zvingani, senhamba yakakwana isina zvidimbu. "
        "Zvitaure zvakajeka pamwe nemutengo wako, semuenzaniso: Pa 20 pockets, ndinogona kuita (mutengo wako) papoketi."
    ),
    "market": (
        "Tsananguro yemusika pachitoro inoratidza mitengo yekutengeserana "
        "inowanzoshandiswa svondo rino paMbare Musika. "
        "Inongova gwara chete, kwete mutemo. AI yekutengeserana ine muganhu wayo wakavanzika usingaonekwi nemunhu."
    ),
    "walk_away": (
        "Kuenda kunopedza nhaurirano pasina dhiri. Hapana chinokusunga. "
        "Dzvanya \"Rega / Enda\" kana nyora \"Hapana dhiri, ndava kuenda\" wotumira. "
        "AI inogonawo kuenda kana musingabvumirani. Unogona kugara watanga imwe nhaurirano itsva."
    ),
    "start_over": (
        "Kuti utange patsva, dzvanya \"Kutaurirana kutsva\" kumusoro kweskrini, wosarudza chitoro zvakare. "
        "Nhaurirano yako yekare inogara sezvayanga iri: kutanga itsva hakuchinji chinhu pairi."
    ),
    "private": (
        "Handikwanisi kuona muganhu wakavanzika weAI yekutengeserana, tsananguro yayo kana zano rayo, "
        "uye hapana munhu muapp anokwanisa. Ndinongoona zvaunoona chete: "
        "tsananguro yemusika, mashoko nemitengo iri paskrini."
    ),
    "limits": (
        "Mashoko ako kuAI anogona kusvika pamavara 2000, uye mibvunzo kwandiri inosvika pamavara 500. "
        "Nhaurirano inoperawo mushure memashoko anenge 40."
    ),
}

_GUIDE_ND: dict[str, str] = {
    "overview": (
        "IMbareTrade AI yimakethe yokuzilolonga ukuthengiselana. Uxoxisana ngentengo le-AI yokuthengiselana esitolo "
        "saseMbare Musika. Ubhala kumbe ukhulume imilayezo yakho, i-AI ikuphendule. "
        "Ungangibuza ukuthi uqala njani, ubeka njani intengo yakho, ibala litshoni, "
        "kumbe ukuthi ingxoxo yakho ihamba njani."
    ),
    "start": (
        "Ukuze uqale: 1. Khetha isitolo (okuthengiswayo ofuna ukukuthenga kumbe ukukuthengisa). "
        "2. Khetha ukuthi i-AI yokuthengiselana iyathenga kumbe iyathengisa; wena uthatha elinye icele. "
        "3. Cindezela Qala ukuxoxisana. I-AI ijwayele ukuqala ngentengo yayo. "
        "4. Phendula ngentengo yakho eyento yinye lokuthi ufuna ezingaki."
    ),
    "counter": (
        "Ukuze wenze intengo yakho, thumela intengo yinye eyento yinye, imali yesitolo leso, "
        "lenani elipheleleyo. Ngokwesibonelo: Okwe 20 pockets, ngingenza US$ (intengo yakho) ngokuphakethe. "
        "Ungacindezela njalo inkinobho ethi \"Phindisa intengo\" ufake intengo yakho. "
        "Qaphela: i-AI ingavuma intengo yakho, lokho kube yisivumelwano esikubophayo."
    ),
    "binding": (
        "Akulalutho olukubophayo kuze kube lesivumelwano esicacileyo. "
        "Uvuma intengo ye-AI ngokuthumela \"Ngiyavuma\" kumbe \"I accept\", "
        "kumbe ngokuphinda intengo yayo njengoba injalo. "
        "I-AI layo ingavuma intengo yakho nxa ufake intengo, imali lenani. "
        "Izimpendulo ezingacacanga njengokuthi \"kulungile\" kumbe \"ok\" azibophi: izakubuza ukuthi uqinisekise. "
        "Nxa idili lenziwe, isikrini sikhombisa ukuthi kuvunyelwene. Lokho kuphela yikho okubalwayo."
    ),
    "accept": (
        "Ukuze uvume intengo ekhona ye-AI, bhala \"Ngiyavuma\" kumbe \"I accept\" ebhokisini "
        "lengxoxo ucindezele Thumela, kumbe cindezela inkinobho ethi \"Ngiyavuma\" uthumele. "
        "Lokhu kuyakubopha entengweni esetafuleni. "
        "Mina angikwazi ukukuvumela: nguwe wedwa ongathumela lowo mlayezo."
    ),
    "clarify": (
        "Nxa i-AI icela ukucaciselwa, ayizwisisanga intengo yakho ngokwaneleyo ukuze "
        "ithathe isinyathelo. Lokhu kwenzakala nxa unikeze imali yonke kulokunika intengo yento yinye, "
        "izintengo ezedlula yinye, intengo elamadijithi edlula 2 emva kwephoyinti, imali engayisiyo yesitolo, "
        "kumbe unganikanga inani elicacileyo. "
        "Thumela intengo yinye eyento yinye ngemali yesitolo lenani elipheleleyo."
    ),
    "currency": (
        "Isitolo sinye ngasinye sisebenzisa imali yinye kuphela: amadola eMelika (USD, US$) "
        "kumbe iZimbabwe Gold (ZiG). Iapp ayisoze yantshintsha phakathi kweUSD leZiG. "
        "Amanothi emakethe angakhombisa izinga lokutshintsha, kodwa yonke intengo kumele ibe semalini "
        "yesitolo leso, kumbe i-AI izakucela ukuthi uyiphinde."
    ),
    "per_unit": (
        "Izintengo lapha ngezeyento yinye. Into yinye yisilinganiso sokuthengiselana sesitolo leso, "
        "njengephakethe le 15 kg kumbe ikhreyithi. Imali yonke itholakala ngokuphindaphinda intengo yento "
        "yinye lenani. Hlala unika intengo yento yinye. Nxa unikeze imali yonke kuphela, "
        "i-AI izakucela ukuthi ucacise."
    ),
    "quantity": (
        "Inani yikuthi ufuna izinto ezingaki, njengenombolo epheleleyo engela zingxenye. "
        "Kukhulume kucace kanye lentengo yakho, ngokwesibonelo: Okwe 20 pockets, "
        "ngingenza (intengo yakho) ngokuphakethe."
    ),
    "market": (
        "Amanothi emakethe esitolo akhombisa intengo ejwayelekileyo kuleli viki eMbare Musika. "
        "Yisiqondiso nje, kayisiyo mithetho. I-AI yokuthengiselana ilomkhawulo wayo osemfihlakalweni ongaziwa muntu."
    ),
    "walk_away": (
        "Ukuhamba kuphelisa ingxoxo kungela dili. Akulalutho olukubophayo. "
        "Cindezela \"Hamba / Yekela\" kumbe bhala \"Akuladili, sengihamba\" uthumele. "
        "I-AI layo ingahamba nxa lingavumelani. Ungahlala uqala enye ingxoxo entsha."
    ),
    "start_over": (
        "Ukuze uqale phansi, cindezela \"Ukuxoxisana okutsha\" phezulu kwesikrini, ukhethe isitolo futhi. "
        "Ingxoxo yakho endala ihlala injalo: ukuqala entsha akuntshintshi lutho kuyo."
    ),
    "private": (
        "Angikwazi ukubona umkhawulo osemfihlakalweni we-AI yokuthengiselana, incazelo yayo kumbe icebo layo, "
        "njalo akulamuntu kuapp okwaziyo. Ngibona kuphela okubonwa nguwe: "
        "amanothi emakethe, imilayezo lezintengo esikrinini."
    ),
    "limits": (
        "Imilayezo yakho ku-AI ingafika emabaleni angu 2000, lemibuzo kimi ifika emabaleni angu 500. "
        "Ingxoxo iyaphela njalo ngemva kwemilayezo engaba ngu 40."
    ),
}

GUIDES: dict[str, dict[str, str]] = {
    "en": GUIDE,
    "sn": _GUIDE_SN,
    "nd": _GUIDE_ND,
}


def guide_for(language: str = "en") -> dict[str, str]:
    return GUIDES.get(language, GUIDE)


def full_guide(language: str = "en") -> str:
    return "\n".join(f"[{k}] {v}" for k, v in guide_for(language).items())


# Order used when the full guide is given to the live model (English default).
FULL_GUIDE = full_guide("en")
