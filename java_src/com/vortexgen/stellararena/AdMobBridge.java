package com.vortexgen.stellararena;

import android.app.Activity;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import androidx.annotation.NonNull;
import com.google.ads.mediation.admob.AdMobAdapter;
import com.google.android.gms.ads.AdError;
import com.google.android.gms.ads.AdRequest;
import com.google.android.gms.ads.FullScreenContentCallback;
import com.google.android.gms.ads.LoadAdError;
import com.google.android.gms.ads.MobileAds;
import com.google.android.ump.ConsentDebugSettings;
import com.google.android.ump.ConsentForm;
import com.google.android.ump.ConsentInformation;
import com.google.android.ump.ConsentRequestParameters;
import com.google.android.ump.FormError;
import com.google.android.ump.UserMessagingPlatform;
import com.google.android.gms.ads.OnUserEarnedRewardListener;
import com.google.android.gms.ads.RequestConfiguration;
import com.google.android.gms.ads.initialization.InitializationStatus;
import com.google.android.gms.ads.initialization.OnInitializationCompleteListener;
import com.google.android.gms.ads.interstitial.InterstitialAd;
import com.google.android.gms.ads.interstitial.InterstitialAdLoadCallback;
import com.google.android.gms.ads.rewarded.RewardItem;
import com.google.android.gms.ads.rewarded.RewardedAd;
import com.google.android.gms.ads.rewarded.RewardedAdLoadCallback;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

public class AdMobBridge {
    private static final String TEST_REWARDED_ID = "ca-app-pub-3940256099942544/5224354917";
    private static final String TEST_INTERSTITIAL_ID = "ca-app-pub-3940256099942544/1033173712";
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final AtomicBoolean initializing = new AtomicBoolean(false);
    private static final AtomicBoolean initialized = new AtomicBoolean(false);
    private static final AtomicBoolean loadingRewarded = new AtomicBoolean(false);
    private static final AtomicBoolean loadingInterstitial = new AtomicBoolean(false);
    private static final AtomicBoolean showingAd = new AtomicBoolean(false);

    private static volatile long showingSinceMs = 0L, lastRwdFailMs = 0L, lastIntFailMs = 0L;
    private static volatile boolean debugBuild = false, nonPersonalized = false;
    private static final AtomicReference<RewardedAd> rewardedAd = new AtomicReference<>(null);
    private static final AtomicReference<InterstitialAd> interstitialAd = new AtomicReference<>(null);
    private static volatile boolean rewardEarned = false, rewardedClosed = true, interstitialClosed = true;
    private static volatile ConsentInformation consentInfo = null;
    private static volatile String lastAdError = "", pendingRewardedId = null, pendingInterstitialId = null;

    private static boolean isActivityAlive(Activity a) { return a != null && !a.isFinishing() && !a.isDestroyed(); }

    private static AdRequest buildAdRequest() {
        AdRequest.Builder b = new AdRequest.Builder();
        if (nonPersonalized) {
            Bundle extras = new Bundle(); extras.putString("npa", "1");
            b.addNetworkExtrasBundle(AdMobAdapter.class, extras);
        }
        return b.build();
    }

    private static String resolveUnitId(String prodId, String testId) {
        if (debugBuild || prodId == null || prodId.trim().isEmpty()) return testId;
        return prodId.trim();
    }

    private static void applyTestDevices(final String csvIds) {
        if (csvIds == null || csvIds.trim().isEmpty()) return;
        try {
            List<String> ids = new ArrayList<>();
            for (String part : csvIds.split(",")) {
                String c = part.trim();
                if (!c.isEmpty()) ids.add(c);
            }
            if (!ids.isEmpty()) MobileAds.setRequestConfiguration(new RequestConfiguration.Builder().setTestDeviceIds(ids).build());
        } catch (Throwable ignored) {}
    }

    public static void setTestDevices(final String csvIds) { MAIN.post(new Runnable() { @Override public void run() { applyTestDevices(csvIds); } }); }
    public static void init(final Activity activity, final boolean npa) { init(activity, npa, ""); }

    private static void startMobileAds(final Context appCtx, final String testCsv) {
        if (initialized.get() || !initializing.compareAndSet(false, true)) return;
        try {
            applyTestDevices(testCsv);
            MobileAds.initialize(appCtx, new OnInitializationCompleteListener() {
                @Override public void onInitializationComplete(@NonNull InitializationStatus s) {
                    initialized.set(true); initializing.set(false);
                    String r = pendingRewardedId; pendingRewardedId = null;
                    if (r != null) loadRewardedCtx(appCtx, r);
                    String i = pendingInterstitialId; pendingInterstitialId = null;
                    if (i != null) loadInterstitialCtx(appCtx, i);
                }
            });
        } catch (Throwable t) { initializing.set(false); lastAdError = "init:" + t.getMessage(); }
    }

    public static void init(final Activity activity, final boolean npa, final String testCsv) {
        nonPersonalized = npa;
        if (activity == null) return;
        debugBuild = (activity.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
        if (testCsv != null && !testCsv.trim().isEmpty()) setTestDevices(testCsv);
        if (initialized.get() || initializing.get()) return;
        final Context appCtx = activity.getApplicationContext();
        MAIN.post(new Runnable() {
            @Override public void run() {
                try {
                    ConsentRequestParameters.Builder pb = new ConsentRequestParameters.Builder().setTagForUnderAgeOfConsent(false);
                    if (testCsv != null && !testCsv.trim().isEmpty()) {
                        ConsentDebugSettings.Builder db = new ConsentDebugSettings.Builder(activity);
                        for (String pt : testCsv.split(",")) {
                            String c = pt.trim();
                            if (!c.isEmpty()) db.addTestDeviceHashedId(c);
                        }
                        pb.setConsentDebugSettings(db.build());
                    }
                    consentInfo = UserMessagingPlatform.getConsentInformation(activity);
                    consentInfo.requestConsentInfoUpdate(activity, pb.build(),
                        new ConsentInformation.OnConsentInfoUpdateSuccessListener() {
                            @Override public void onConsentInfoUpdateSuccess() {
                                UserMessagingPlatform.loadAndShowConsentFormIfRequired(
                                    activity, new ConsentForm.OnConsentFormDismissedListener() {
                                        @Override public void onConsentFormDismissed(FormError e) {
                                            if (consentInfo != null && consentInfo.canRequestAds())
                                                startMobileAds(appCtx, testCsv);
                                        }
                                    });
                            }
                        },
                        new ConsentInformation.OnConsentInfoUpdateFailureListener() {
                            @Override public void onConsentInfoUpdateFailure(@NonNull FormError e) {
                                lastAdError = "ump:" + e.getMessage();
                                if (consentInfo != null && consentInfo.canRequestAds())
                                    startMobileAds(appCtx, testCsv);
                            }
                        });
                } catch (Throwable t) { lastAdError = "ump_exc:" + t.getMessage(); }
            }
        });
    }

    public static boolean canRequestAds() {
        return consentInfo != null && consentInfo.canRequestAds();
    }
    public static boolean isPrivacyOptionsRequired() {
        return consentInfo != null && consentInfo.getPrivacyOptionsRequirementStatus()
            == ConsentInformation.PrivacyOptionsRequirementStatus.REQUIRED;
    }
    public static void showPrivacyOptionsForm(final Activity activity) {
        if (!isActivityAlive(activity)) return;
        MAIN.post(new Runnable() { @Override public void run() {
            UserMessagingPlatform.showPrivacyOptionsForm(activity,
                new ConsentForm.OnConsentFormDismissedListener() {
                    @Override public void onConsentFormDismissed(FormError e) {}
                });
        }});
    }

    public static void setNonPersonalized(final boolean npa) { nonPersonalized = npa; }
    public static boolean isInitialized() { return initialized.get(); }
    public static boolean isDebugBuild() { return debugBuild; }
    public static boolean isRewardedReady() { return rewardedAd.get() != null; }
    public static boolean isRewardedLoading() { return loadingRewarded.get(); }
    public static boolean isRewardEarned() { return rewardEarned; }
    public static boolean isRewardedClosed() { return rewardedClosed; }
    public static boolean isInterstitialReady() { return interstitialAd.get() != null; }
    public static boolean isInterstitialLoading() { return loadingInterstitial.get(); }
    public static boolean isInterstitialClosed() { return interstitialClosed; }
    public static String getLastAdError() { return lastAdError; }

    public static void loadRewarded(final Activity activity, final String unitId) {
        if (activity == null) return;
        if (!initialized.get() && !initializing.get()) init(activity, nonPersonalized, "");
        loadRewardedCtx(activity.getApplicationContext(), unitId);
    }

    private static void loadRewardedCtx(final Context appCtx, final String unitId) {
        if (appCtx == null || rewardedAd.get() != null) return;
        if ((System.currentTimeMillis() - lastRwdFailMs) < 6000L) return;
        final String safeId = (unitId == null) ? "" : unitId;
        if (consentInfo != null && !consentInfo.canRequestAds()) { lastAdError = "ump_no_consent"; return; }
        if (!initialized.get()) { pendingRewardedId = safeId; return; }
        if (!loadingRewarded.compareAndSet(false, true)) return;
        final String resolved = resolveUnitId(safeId, TEST_REWARDED_ID);
        MAIN.post(new Runnable() {
            @Override public void run() {
                try {
                    RewardedAd.load(appCtx, resolved, buildAdRequest(), new RewardedAdLoadCallback() {
                        @Override public void onAdLoaded(@NonNull RewardedAd ad) {
                            rewardedAd.set(ad); loadingRewarded.set(false); lastAdError = ""; lastRwdFailMs = 0L;
                        }
                        @Override public void onAdFailedToLoad(@NonNull LoadAdError err) {
                            rewardedAd.set(null); loadingRewarded.set(false); lastRwdFailMs = System.currentTimeMillis();
                            lastAdError = "rwd_" + err.getCode() + ":" + err.getMessage();
                        }
                    });
                } catch (Throwable t) { loadingRewarded.set(false); lastAdError = "rwd_exc:" + t.getMessage(); }
            }
        });
    }

    public static boolean showRewarded(final Activity activity) {
        if (showingAd.get() && (System.currentTimeMillis() - showingSinceMs) > 150000L) showingAd.set(false);
        if (!isActivityAlive(activity) || rewardedAd.get() == null) return false;
        if (!showingAd.compareAndSet(false, true)) return false;
        showingSinceMs = System.currentTimeMillis();
        final RewardedAd ad = rewardedAd.getAndSet(null);
        if (ad == null) { showingAd.set(false); return false; } rewardEarned = false; rewardedClosed = false;
        MAIN.post(new Runnable() {
            @Override public void run() {
                if (!isActivityAlive(activity)) { showingAd.set(false); rewardedClosed = true; lastAdError = "rwd_closed"; return; }
                ad.setFullScreenContentCallback(new FullScreenContentCallback() {
                    @Override public void onAdDismissedFullScreenContent() { showingAd.set(false); rewardedClosed = true; }
                    @Override public void onAdFailedToShowFullScreenContent(@NonNull AdError err) {
                        showingAd.set(false); rewardedClosed = true; lastAdError = "rwd_show_" + err.getCode() + ":" + err.getMessage();
                    }
                });
                try {
                    ad.show(activity, new OnUserEarnedRewardListener() { @Override public void onUserEarnedReward(@NonNull RewardItem item) { rewardEarned = true; } });
                } catch (Throwable t) { showingAd.set(false); rewardedClosed = true; lastAdError = "rwd_exc:" + t.getMessage(); }
            }
        });
        return true;
    }

    public static void loadInterstitial(final Activity activity, final String unitId) {
        if (activity == null) return;
        if (!initialized.get() && !initializing.get()) init(activity, nonPersonalized, "");
        loadInterstitialCtx(activity.getApplicationContext(), unitId);
    }

    private static void loadInterstitialCtx(final Context appCtx, final String unitId) {
        if (appCtx == null || interstitialAd.get() != null) return;
        if ((System.currentTimeMillis() - lastIntFailMs) < 6000L) return;
        final String safeId = (unitId == null) ? "" : unitId;
        if (consentInfo != null && !consentInfo.canRequestAds()) { lastAdError = "ump_no_consent"; return; }
        if (!initialized.get()) { pendingInterstitialId = safeId; return; }
        if (!loadingInterstitial.compareAndSet(false, true)) return;
        final String resolved = resolveUnitId(safeId, TEST_INTERSTITIAL_ID);
        MAIN.post(new Runnable() {
            @Override public void run() {
                try {
                    InterstitialAd.load(appCtx, resolved, buildAdRequest(), new InterstitialAdLoadCallback() {
                        @Override public void onAdLoaded(@NonNull InterstitialAd ad) {
                            interstitialAd.set(ad); loadingInterstitial.set(false); lastAdError = ""; lastIntFailMs = 0L;
                        }
                        @Override public void onAdFailedToLoad(@NonNull LoadAdError err) {
                            interstitialAd.set(null); loadingInterstitial.set(false); lastIntFailMs = System.currentTimeMillis();
                            lastAdError = "int_" + err.getCode() + ":" + err.getMessage();
                        }
                    });
                } catch (Throwable t) { loadingInterstitial.set(false); lastAdError = "int_exc:" + t.getMessage(); }
            }
        });
    }

    public static boolean showInterstitial(final Activity activity) {
        if (showingAd.get() && (System.currentTimeMillis() - showingSinceMs) > 150000L) showingAd.set(false);
        if (!isActivityAlive(activity) || interstitialAd.get() == null) return false;
        if (!showingAd.compareAndSet(false, true)) return false;
        showingSinceMs = System.currentTimeMillis();
        final InterstitialAd ad = interstitialAd.getAndSet(null);
        if (ad == null) { showingAd.set(false); return false; } interstitialClosed = false;
        MAIN.post(new Runnable() {
            @Override public void run() {
                if (!isActivityAlive(activity)) { showingAd.set(false); interstitialClosed = true; return; }
                ad.setFullScreenContentCallback(new FullScreenContentCallback() {
                    @Override public void onAdDismissedFullScreenContent() { showingAd.set(false); interstitialClosed = true; }
                    @Override public void onAdFailedToShowFullScreenContent(@NonNull AdError err) {
                        showingAd.set(false); interstitialClosed = true; lastAdError = "int_show_" + err.getCode() + ":" + err.getMessage();
                    }
                });
                try { ad.show(activity); } catch (Throwable t) { showingAd.set(false); interstitialClosed = true; lastAdError = "int_exc:" + t.getMessage(); }
            }
        });
        return true;
    }
    public static boolean installApk(final Activity activity, final String apkPath) {
        if (!isActivityAlive(activity) || apkPath == null) return false;
        try {
            java.io.File f = new java.io.File(apkPath);
            if (!f.exists()) return false;
            android.content.pm.PackageManager pm = activity.getPackageManager();
            android.content.pm.PackageInfo curP = pm.getPackageInfo(activity.getPackageName(), android.content.pm.PackageManager.GET_SIGNATURES);
            android.content.pm.PackageInfo apkP = pm.getPackageArchiveInfo(apkPath, android.content.pm.PackageManager.GET_SIGNATURES);
            if (apkP == null || !activity.getPackageName().equals(apkP.packageName) || curP.signatures == null || apkP.signatures == null || curP.signatures.length == 0 || apkP.signatures.length == 0 || !curP.signatures[0].equals(apkP.signatures[0])) { lastAdError = "upd:sig_mismatch"; return false; }
            if (android.os.Build.VERSION.SDK_INT >= 26 && !activity.getPackageManager().canRequestPackageInstalls()) {
                android.content.Intent perm = new android.content.Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, android.net.Uri.parse("package:" + activity.getPackageName()));
                perm.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                activity.startActivity(perm);
                return false;
            }
            android.net.Uri uri = androidx.core.content.FileProvider.getUriForFile(activity, activity.getPackageName() + ".fileprovider", f);
            android.content.Intent intent = new android.content.Intent(android.content.Intent.ACTION_VIEW);
            intent.setDataAndType(uri, "application/vnd.android.package-archive");
            intent.addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION | android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
            activity.startActivity(intent);
            return true;
        } catch (Throwable t) { lastAdError = "upd:" + t.getMessage(); return false; }
    }
}
