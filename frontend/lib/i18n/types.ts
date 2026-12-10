// Trilingual i18n types for MbareTrade AI (English, chiShona, isiNdebele).
// Pure TypeScript types (no React, no `@/` imports) so Node unit tests can import cleanly.

export type Language = "en" | "sn" | "nd";

export interface LanguageMeta {
  code: Language;
  /** Short pill label shown in compact header controls ("EN", "SN", "ND"). */
  shortLabel: string;
  /** Full accessible & human-readable language name ("English", "chiShona", "isiNdebele"). */
  label: string;
  /** Ordered BCP-47 speech-to-text recognition fallback chain. */
  sttLangs: readonly string[];
  /** Ordered BCP-47 text-to-speech voice preference list. */
  ttsLangs: readonly string[];
}

export interface OnboardingStepCopy {
  title: string;
  body: string;
}

export interface Dictionary {
  common: {
    appName: string;
    agent: string;
    you: string;
    buyer: string;
    seller: string;
    youBuy: string;
    youSell: string;
    agentSells: string;
    agentBuys: string;
    agentAsks: string;
    agentOffers: string;
    youAsk: string;
    youOffer: string;
    perUnitPrefix: string;
    inTotal: string;
    to: string;
    readAloud: string;
    stopReading: string;
    autoReadOn: string;
    autoReadOff: string;
    autoReadShort: string;
    autoReadTooltip: string;
    languageLabel: string;
    languageTooltip: string;
    themeLight: string;
    themeDark: string;
  };
  viewMode: {
    ariaLabel: string;
    simple: string;
    detailed: string;
    tooltip: string;
  };
  statusBar: {
    bindingAgreed: string;
    bindingNoDeal: string;
    bindingNone: string;
    helpShort: string;
    helpFull: string;
    progressAria: string;
    currentStepSr: string;
    stepPickStall: string;
    stepHaggle: string;
    stepDealAgreed: string;
    stepNoDeal: string;
    stepDealOrNoDeal: string;
  };
  onboarding: {
    languagePrompt: string;
    stepOf: string;
    skipIntro: string;
    next: string;
    gotIt: string;
    steps: readonly [OnboardingStepCopy, OnboardingStepCopy, OnboardingStepCopy];
  };
  appShell: {
    openingMarket: string;
    lastSessionGone: string;
    lastSessionReopenFailed: string;
    negotiationLostTitle: string;
    negotiationLostToast: string;
    negotiationLostNotice: string;
  };
  setup: {
    heading: string;
    introBeforeBinding: string;
    introBindingWord: string;
    introAfterBinding: string;
    subIntroBeforePerUnit: string;
    subIntroPerUnitWord: string;
    subIntroBetween: string;
    subIntroAfterZig: string;
    noticeTitle: string;
    pickStall: string;
    marketPriceThisWeek: string;
    loadingStalls: string;
    loadAgain: string;
    errorTitle: string;
    errorBody: string;
    emptyTitle: string;
    emptyBody: string;
    yourSide: string;
    agentSellsHint: string;
    agentBuysHint: string;
    whoOpens: string;
    theAgent: string;
    agentOpensHint: string;
    youOpenHint: string;
    summaryBuy: string;
    summarySell: string;
    pickStallPrompt: string;
    createErrorTitle: string;
    createErrorHint: string;
    starting: string;
    startHaggling: string;
    perUnitInCurrency: string;
  };
  workspace: {
    badgeAgreed: string;
    badgeNoDeal: string;
    badgeClosed: string;
    badgeHaggling: string;
    newNegotiation: string;
    confirmLeaveActive: string;
    closedAgreed: string;
    closedNoDeal: string;
    closedGeneric: string;
    headingSr: string;
    conversationAria: string;
    conversationScrollableAria: string;
    termsHeading: string;
    termsMobileLabel: string;
    termsMobileDescription: string;
    termsSummaryAgreed: string;
    termsSummaryAgent: string;
    termsSummaryNone: string;
    toastAgreedTitle: string;
    toastAgreedDesc: string;
    toastNoDealTitle: string;
    toastNoDealDesc: string;
    toastNotSentTitle: string;
    toastNotSentDesc: string;
    toastSendAgain: string;
    sessionGoneFallback: string;
    sessionClosedFallback: string;
  };
  timeline: {
    youOpenTitle: string;
    youOpenHint: string;
    conversationAria: string;
    sending: string;
    notSentYet: string;
    agentReplying: string;
    turnLabel: string;
    repliedIn: string;
    repliedInTitle: string;
    agreedPrefix: string;
    onTheTablePrefix: string;
    agentReadAsPrefix: string;
    needsReply: string;
    screenReaderTerms: string;
    actionCounteroffer: string;
    actionAccept: string;
    actionReject: string;
    actionClarification: string;
  };
  composer: {
    closedTitle: string;
    quickRepliesAria: string;
    acceptLabel: string;
    acceptPrefill: string;
    acceptTooltip: string;
    counterLabel: string;
    counterPrefillQty: string;
    counterPrefillNoQty: string;
    walkAwayLabel: string;
    walkAwayPrefill: string;
    inputLabel: string;
    placeholder: string;
    sendingAria: string;
    sendAria: string;
    enterHint: string;
    bindingHintBefore: string;
    bindingHintWord: string;
    bindingHintAfter: string;
    charCount: string;
    charCountSr: string;
  };
  termsColumn: {
    dealAgreed: string;
    viewReceipt: string;
    agentOffer: string;
    agentLastOffer: string;
    inTotalFor: string;
    agentNoPriceYet: string;
    yourLastOffer: string;
    differentQuantities: string;
    youNoPriceYet: string;
    marketThisWeek: string;
    aboutMarketPrice: string;
    bindingFinalBefore: string;
    bindingWord: string;
    bindingFinalAfter: string;
    bindingFinalBody: string;
    noDealTitle: string;
    noDealBodyBefore: string;
    walkAwayWord: string;
    closedTitle: string;
    closedBody: string;
    notBindingBefore: string;
    notBindingAfter: string;
    notBindingBodyBefore: string;
    counterWord: string;
    notBindingBodyMiddle: string;
    notBindingBodyAfter: string;
    engine: string;
    status: string;
    agentRole: string;
    serverTurn: string;
    session: string;
    stall: string;
    offerHistory: string;
    noPricesYet: string;
    offerHistoryCaption: string;
    colTurn: string;
    colWho: string;
    colPrice: string;
    colQty: string;
    colTotal: string;
    downloadJson: string;
  };
  confirmDeal: {
    title: string;
    description: string;
    unitPrice: string;
    quantity: string;
    currency: string;
    total: string;
    warningStrong: string;
    warningMessage: string;
    keepNegotiating: string;
    confirmButton: string;
  };
  dealReceipt: {
    title: string;
    description: string;
    unitPrice: string;
    quantity: string;
    total: string;
    currency: string;
    reference: string;
    agreedAt: string;
    marketGuide: string;
    subtitle: string;
    verifiedStamp: string;
    bindingFooter: string;
    downloadImage: string;
    savingImage: string;
    toastImageSaved: string;
    toastImageFailed: string;
    downloadTranscript: string;
    copyTerms: string;
    copied: string;
    toastCopied: string;
    toastCopyFailedTitle: string;
    toastCopyFailedDesc: string;
  };
  sendError: {
    closedTitle: string;
    retryableTitle: string;
    rejectedTitle: string;
    closedNext: string;
    retryableNext: string;
    rejectedNext: string;
    sendAgain: string;
  };
  modeIndicator: {
    connecting: string;
    connectingDetail: string;
    demo: string;
    demoShort: string;
    demoDetail: string;
    live: string;
    liveDetail: string;
    scripted: string;
    scriptedDetail: string;
    connected: string;
    connectedDetail: string;
  };
  priceRail: {
    pricePerIn: string;
    svgTitle: string;
    noPricesYet: string;
    emptyPrompt: string;
    samePrice: string;
    apartPerUnit: string;
    differentQuantities: string;
    dealAgreedAt: string;
    dealAgreed: string;
    noDeal: string;
    endedApart: string;
    negotiationEnded: string;
    noneYet: string;
    captionFor: string;
    summaryUnitPrices: string;
    summaryAgentPrices: string;
    summaryYourPrices: string;
    summaryAgreed: string;
    summaryNoDeal: string;
    summaryNoDealApart: string;
    summarySamePrice: string;
    summaryApart: string;
  };
  glossary: {
    zig: string;
    usd: string;
    perUnit: string;
    binding: string;
    counter: string;
    walkAway: string;
  };
  helper: {
    title: string;
    description: string;
    welcomeTitle: string;
    welcomeBody: string;
    starters: readonly [string, string, string, string];
    youAskedSr: string;
    guideSr: string;
    thinking: string;
    failedTitle: string;
    failedBody: string;
    askAgain: string;
    suggestedAria: string;
    inputLabel: string;
    placeholder: string;
    askAria: string;
    useInMessage: string;
    draftPrefix: string;
    quickAnswer: string;
    autoReadLabel: string;
    toastAddedTitle: string;
    toastAddedDesc: string;
  };
  voice: {
    privacyTooltip: string;
    stopAndReviewTooltip: string;
    consentTitle: string;
    consentDescription: string;
    consentBullet1: string;
    consentBullet2: string;
    consentBullet3Before: string;
    privacyLink: string;
    notNow: string;
    useVoiceInput: string;
    stopVoiceAria: string;
    speakMessageAria: string;
    finishing: string;
    listening: string;
    speakNowPrompt: string;
    fallbackHint: string;
    errorDenied: string;
    errorNoSpeech: string;
    errorNetwork: string;
    errorUnavailable: string;
    errorOther: string;
  };
  maintenance: {
    statusBadge: string;
    checkingBadge: string;
    pausedBadge: string;
    heading: string;
    bodyReconnecting: string;
    bodyScheduled: string;
    countdownLabelAuto: string;
    countdownLabelScheduled: string;
    countdownChecking: string;
    countdownPaused: string;
    unitDays: string;
    unitHours: string;
    unitMinutes: string;
    unitSeconds: string;
    checkNow: string;
    checkingNow: string;
    pauseAuto: string;
    resumeAuto: string;
    safeDealsTitle: string;
    safeDealsBody: string;
    autoReconnectTitle: string;
    autoReconnectBody: string;
    lastChecked: string;
    attemptCount: string;
    notCheckedYet: string;
    stillOfflineNotice: string;
    footerNote: string;
  };
  intelligence: {
    navLabel: string;
    backToTrading: string;
    pageTitle: string;
    pageSubtitle: string;
    advisoryBadge: string;
    kpiSectionTitle: string;
    loadingOverview: string;
    errorTitle: string;
    errorBody: string;
    retry: string;
    forecasterTitle: string;
    forecasterSubtitle: string;
    selectStallLabel: string;
    seasonMonthLabel: string;
    lorryArrivalsLabel: string;
    lorryUnit: string;
    rainfallIndexLabel: string;
    rainfallDrought: string;
    rainfallNormal: string;
    rainfallHeavy: string;
    fuelIndexLabel: string;
    spoilageHoursLabel: string;
    hoursUnit: string;
    bayOccupancyLabel: string;
    presetNormal: string;
    presetGlut: string;
    presetDrought: string;
    presetSpoilage: string;
    runForecast: string;
    runningForecast: string;
    forecastError: string;
    predictedFairPrice: string;
    confidenceBand: string;
    marketGuideBand: string;
    vsMidpoint: string;
    spoilageRiskLabel: string;
    bayStressLabel: string;
    riskLow: string;
    riskMedium: string;
    riskHigh: string;
    stressCalm: string;
    stressBusy: string;
    stressCongested: string;
    topDriversLabel: string;
    advisorySummaryLabel: string;
    pulseTitle: string;
    pulseSubtitle: string;
    pulseClickHint: string;
    colCommodity: string;
    colDistrict: string;
    colMarketGuide: string;
    colFairPrice: string;
    colLorries: string;
    colOccupancy: string;
    colRiskStress: string;
    selectedStallBadge: string;
    loadInForecaster: string;
    modelsTitle: string;
    modelsSubtitle: string;
    datasetMeta: string;
    trainTestSplit: string;
    featureImportancesLabel: string;
    taskRegression: string;
    taskClassification: string;
    taskAnomaly: string;
    datasetExplorerTitle: string;
    datasetExplorerSubtitle: string;
    showDataset: string;
    hideDataset: string;
    filterAllCommodities: string;
    loadingDataset: string;
    datasetRowsSummary: string;
    months: readonly [
      string,
      string,
      string,
      string,
      string,
      string,
      string,
      string,
      string,
      string,
      string,
      string,
    ];
  };
  offerGuard: {
    totalConfusionTitle: string;
    anomalyTitle: string;
    useSuggestedPrice: string;
    dismissAlert: string;
    dealChance: string;
    postureStrong: string;
    postureBalanced: string;
    postureRisky: string;
    advisoryNote: string;
  };
}
