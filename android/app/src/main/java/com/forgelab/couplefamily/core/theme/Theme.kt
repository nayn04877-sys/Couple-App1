package com.forgelab.couplefamily.core.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

val Midnight = Color(0xFF0A0E27)
val MidnightSurface = Color(0xFF11162F)
val NeonCyan = Color(0xFF22D3EE)
val DeepPurple = Color(0xFF7C3AED)
val SoftWhite = Color(0xFFF4F7FF)
val GlassBorder = Color(0x3322D3EE)
val MutedText = Color(0xFF8B93B0)
val Danger = Color(0xFFFF5470)
val Success = Color(0xFF34D399)

private val DarkColors = darkColorScheme(
    primary = NeonCyan,
    onPrimary = Midnight,
    secondary = DeepPurple,
    onSecondary = SoftWhite,
    background = Midnight,
    onBackground = SoftWhite,
    surface = MidnightSurface,
    onSurface = SoftWhite,
    surfaceVariant = Color(0xFF1A2140),
    onSurfaceVariant = MutedText,
    error = Danger,
)

private val ForgeTypography = Typography(
    displayLarge = TextStyle(fontSize = 40.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.6).sp),
    headlineMedium = TextStyle(fontSize = 26.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.2).sp),
    titleLarge = TextStyle(fontSize = 20.sp, fontWeight = FontWeight.SemiBold),
    titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.Medium),
    bodyLarge = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.Normal, lineHeight = 24.sp),
    bodyMedium = TextStyle(fontSize = 14.sp, lineHeight = 20.sp),
    labelSmall = TextStyle(fontSize = 11.sp, letterSpacing = 0.4.sp, fontWeight = FontWeight.Medium),
)

@Composable
fun ForgeLabTheme(darkTheme: Boolean = true, content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (darkTheme || isSystemInDarkTheme()) DarkColors else DarkColors,
        typography = ForgeTypography,
        content = content,
    )
}
