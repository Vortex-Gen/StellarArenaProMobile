package com.vortexgen.stellararena;

import android.app.Activity;
import android.content.pm.ApplicationInfo;
import android.os.Bundle;
import androidx.annotation.NonNull;
import com.google.ads.mediation.admob.AdMobAdapter;
import com.google.android.gms.ads.AdError;
import com.google.android.gms.ads.AdRequest;
import com.google.android.gms.ads.FullScreenContentCallback;
import com.google.android.gms.ads.LoadAdError;
import com.google.android.gms.ads.MobileAds;
import com.google.android.gms.ads.OnUserEarnedRewardListener;
import com.google.android.gms.ads.RequestConfiguration;
import com.google.android.gms.ads.interstitial.InterstitialAd;
import com.google.android.gms.ads.interstitial.InterstitialAdLoadCallback;
import com.google.android.gms.ads.rewarded.RewardItem;
import com.google.android.gms.ads.rewarded.RewardedAd;
import com.google.android.gms.ads.rewarded.RewardedAdLoadCallback;
import java.util.ArrayList;
import java.util.List;

public class AdMobBridge {
    private static final String TEST_REWARDED_ID = "ca-app-pub-3940256099942544/5224354917";
    private static final String TEST_INTERSTITIAL_ID = "ca-app-pub-3940256099942544/1033173712";

    private static volatile boolean initialized = false;
    private static volatile boolean debugBuild = false;
    private static volatile boolean nonPersonalized = false;
    private static volatile boolean loadingRewarded = false;
    private static volatile boolean loadingInterstitial = false;
    private static volatile RewardedAd rewardedAd = null;
    private static volatile InterstitialAd interstitialAd = null;
    private static volatile boolean rewardEarned = false;
    private static volatile boolean rewardedClosed = true;
    private static volatile boolean interstitialClosed = true;
    private static volatile String lastAdError = "";

    private static AdRequest buildAdRequest() {
        AdRequest.Builder builder = new AdRequest.Builder();
        if (nonPersonalized) {
            Bundle extras = new Bundle();
            extras.putString("npa", "1");
            builder.addNetworkExtrasBundle(AdMobAdapter.class, extras);
        }
        return builder.build();
    }

    private static String resolveUnitId(String prodId, String testId) {
        if (debugBuild || prodId == null || prodId.trim().isEmpty()) {
            return testId;
        }
        return prodId;
    }

    public static void setTestDevices(final String csvIds) {
        if (csvIds == null || csvIds.trim().isEmpty()) return;
        try {
            List<String> ids = new ArrayList<>();
            for (String part : csvIds.split(",")) {
                String clean = part.trim();
                if (!clean.isEmpty()) ids.add(clean);
            }
            if (ids.isEmpty()) return;
            RequestConfiguration cfg = new RequestConfiguration.Builder()
                .setTestDeviceIds(ids)
                .build();
            MobileAds.setRequestConfiguration(cfg);
        } catch (Exception ignored) {}
    }

    public static void init(final Activity activity, final boolean npa) {
        init(activity, npa, "");
    }

    public static void init(final Activity activity, final boolean npa, final String testCsv) {
        nonPersonalized = npa;
        if (activity == null) return;
        debugBuild = (activity.getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
        if (initialized) {
            if (testCsv != null && !testCsv.trim().isEmpty()) {
                setTestDevices(testCsv);
            }
            return;
        }
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                try {
                    if (testCsv != null && !testCsv.trim().isEmpty()) {
                        setTestDevices(testCsv);
                    }
                    MobileAds.initialize(activity);
                    initialized = true;
                } catch (Exception ignored) {}
            }
        });
    }

    public static void setNonPersonalized(final boolean npa) {
        nonPersonalized = npa;
    }

    public static boolean isDebugBuild() { return debugBuild; }
    public static boolean isRewardedReady() { return rewardedAd != null; }
    public static boolean isRewardEarned() { return rewardEarned; }
    public static boolean isRewardedClosed() { return rewardedClosed; }
    public static boolean isInterstitialReady() { return interstitialAd != null; }
    public static boolean isInterstitialClosed() { return interstitialClosed; }
    public static String getLastAdError() { return lastAdError; }

    public static void loadRewarded(final Activity activity, final String unitId) {
        if (activity == null || rewardedAd != null || loadingRewarded) return;
        loadingRewarded = true;
        final String resolved = resolveUnitId(unitId, TEST_REWARDED_ID);
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                RewardedAd.load(activity, resolved, buildAdRequest(), new RewardedAdLoadCallback() {
                    @Override
                    public void onAdLoaded(@NonNull RewardedAd ad) {
                        rewardedAd = ad;
                        loadingRewarded = false;
                        lastAdError = "";
                    }
                    @Override
                    public void onAdFailedToLoad(@NonNull LoadAdError err) {
                        rewardedAd = null;
                        loadingRewarded = false;
                        lastAdError = err.getMessage();
                    }
                });
            }
        });
    }

    public static boolean showRewarded(final Activity activity) {
        if (activity == null || rewardedAd == null) return false;
        rewardEarned = false;
        rewardedClosed = false;
        final RewardedAd ad = rewardedAd;
        rewardedAd = null;
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                ad.setFullScreenContentCallback(new FullScreenContentCallback() {
                    @Override
                    public void onAdDismissedFullScreenContent() { rewardedClosed = true; }
                    @Override
                    public void onAdFailedToShowFullScreenContent(@NonNull AdError err) {
                        rewardedClosed = true;
                        lastAdError = err.getMessage();
                    }
                });
                ad.show(activity, new OnUserEarnedRewardListener() {
                    @Override
                    public void onUserEarnedReward(@NonNull RewardItem item) { rewardEarned = true; }
                });
            }
        });
        return true;
    }

    public static void loadInterstitial(final Activity activity, final String unitId) {
        if (activity == null || interstitialAd != null || loadingInterstitial) return;
        loadingInterstitial = true;
        final String resolved = resolveUnitId(unitId, TEST_INTERSTITIAL_ID);
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                InterstitialAd.load(activity, resolved, buildAdRequest(), new InterstitialAdLoadCallback() {
                    @Override
                    public void onAdLoaded(@NonNull InterstitialAd ad) {
                        interstitialAd = ad;
                        loadingInterstitial = false;
                        lastAdError = "";
                    }
                    @Override
                    public void onAdFailedToLoad(@NonNull LoadAdError err) {
                        interstitialAd = null;
                        loadingInterstitial = false;
                        lastAdError = err.getMessage();
                    }
                });
            }
        });
    }

    public static boolean showInterstitial(final Activity activity) {
        if (activity == null || interstitialAd == null) return false;
        interstitialClosed = false;
        final InterstitialAd ad = interstitialAd;
        interstitialAd = null;
        activity.runOnUiThread(new Runnable() {
            @Override
            public void run() {
                ad.setFullScreenContentCallback(new FullScreenContentCallback() {
                    @Override
                    public void onAdDismissedFullScreenContent() { interstitialClosed = true; }
                    @Override
                    public void onAdFailedToShowFullScreenContent(@NonNull AdError err) {
                        interstitialClosed = true;
                        lastAdError = err.getMessage();
                    }
                });
                ad.show(activity);
            }
        });
        return true;
    }
}
