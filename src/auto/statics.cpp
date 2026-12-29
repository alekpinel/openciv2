/* The game's objects in static data: the fonts, windows, sprites, palettes,
 * menus and the rest that the original built before WinMain and destroyed
 * at exit.  Its C++ runtime ran one start-up function per object (MSVC's
 * _$E functions, listed in its initializer table), each calling a
 * constructor function and registering a destructor function with atexit;
 * here one function builds them all in that order and one destroys them
 * in the reverse order.  The addresses are those of the original's
 * start-up and constructor functions. */
#include "auto_common.h"

extern "C" void game_statics_destruct(void);

/* (port) Called by main() before the game's WinMain, as the original's C
   runtime ran its initializer table; registers game_statics_destruct. */
extern "C" void game_statics_construct(void)
{
  /* minimap_window (00406a80, 00406a9a) */
  ((FrameWindow *)((i8 *)&minimap_state.window))->FrameWindow::construct();
  /* setup_backdrop_surface (00419c20, 00419c3a) */
  surface_ctor((DibSurface *)((i8 *)&minimap_window_block.setup_backdrop_surface));
  /* strpool_block (004289e0, 004289f5) */
  ((MemBlock *)((i8 *)&strpool_block_block.strpool_block))->construct();
  /* credits_font (0042a380, 0042a39a) */
  ((GameFont *)((i8 *)&credits_font_block.credits_font))->init_styled(0,0x18,1);
  /* advisor_font (0042a3f1, 0042a40b) */
  ((GameFont *)((i8 *)&advisor_font_block.advisor_font))->init(0,0x12);
  /* hall_of_fame_font (0042a460, 0042a47a) */
  ((GameFont *)((i8 *)&advisor_window_block.hall_of_fame_font))->init_styled(0,0x10,1);
  /* advisor_bold_font (0042a4d1, 0042a4eb) */
  ((GameFont *)((i8 *)&advisor_bold_font))->init_styled(0,0xe,1);
  /* civ_rating_title_font (0042a542, 0042a55c) */
  ((GameFont *)((i8 *)&civ_rating_title_font_block.civ_rating_title_font))->init_styled(0,0xc,1);
  /* advisor_button_font (0042a5b3, 0042a5cd) */
  ((GameFont *)((i8 *)&advisor_button_font_block.advisor_button_font))->init(0,0x10);
  /* advisor_window (0042a622, 0042a63c) */
  new (&advisor_state.window, GameNewAt()) PictureWindow;
  /* casualty_window (0042a68d, 0042a6a7) */
  new (&casualty.window, GameNewAt()) PictureWindow;
  /* tiles_dll (0042a6f8, 0042a712) */
  ((DllHandle *)((i8 *)&tiles_dll_block.tiles_dll))->resource_dll_load((const char*)&str_tiles_dll);
  /* credits_text (004371b3, 004371c8) */
  ((MemBlock *)((i8 *)&advisor_window_block.credits_text_block))->construct();
  /* terrain_base_sprites (00447320, 0044733a) */
  crt_vector_ctor_iterator(&terrain_base_sprites_block.terrain_base_sprites[0],0x3c,0xb,sprite_init,sprite_destroy);
  /* terrain_dither_sprites (004473a2, 004473bc) */
  crt_vector_ctor_iterator(&map_cursor_sprite_block.terrain_dither_sprites[0][0],0x3c,0x34,sprite_init,sprite_destroy);
  /* river_sprites (00447424, 0044743e) */
  crt_vector_ctor_iterator(&icon_misc_sprites_block.river_sprites[0],0x3c,0x10,sprite_init,sprite_destroy);
  /* forest_sprites (004474a6, 004474c0) */
  crt_vector_ctor_iterator(&forest_sprites[0],0x3c,0x10,sprite_init,sprite_destroy);
  /* mountain_sprites (00447528, 00447542) */
  crt_vector_ctor_iterator(&mountain_sprites[0],0x3c,0x10,sprite_init,sprite_destroy);
  /* hill_sprites (004475aa, 004475c4) */
  crt_vector_ctor_iterator(&hill_sprites_block.hill_sprites[0],0x3c,0x10,sprite_init,sprite_destroy);
  /* hut_sprite (0044762c, 00447646) */
  sprite_init((Sprite *)((i8 *)&hut_sprite));
  /* unused_sprite_pair (00447697, 004476b1) */
  crt_vector_ctor_iterator(&war_icon_sprite_block.unused_sprite_pair[0],0x3c,2,sprite_init,sprite_destroy);
  /* tile_pick_mask_sprite (00447719, 00447733) */
  sprite_init((Sprite *)((i8 *)&tile_pick_mask_sprite_block.tile_pick_mask_sprite));
  /* tile_direction_mask_sprite (00447784, 0044779e) */
  sprite_init((Sprite *)((i8 *)&tile_direction_mask_sprite));
  /* unexplored_tile_sprite (004477ef, 00447809) */
  sprite_init((Sprite *)((i8 *)&unexplored_tile_sprite));
  /* coast_quarter_sprites (0044785a, 00447874) */
  crt_vector_ctor_iterator(&tutorial_icon_sprite_block.coast_quarter_sprites[0][0],0x3c,0x20,sprite_init,sprite_destroy);
  /* river_mouth_sprites (004478dc, 004478f6) */
  crt_vector_ctor_iterator(&tile_pick_mask_sprite_block.river_mouth_sprites[0],0x3c,4,sprite_init,sprite_destroy);
  /* road_sprites (0044795e, 00447978) */
  crt_vector_ctor_iterator(&road_sprites_block.road_sprites[0],0x3c,0x12,sprite_init,sprite_destroy);
  /* land_improvement_sprites (004479e0, 004479fa) */
  crt_vector_ctor_iterator(&land_improvement_sprites_block.land_improvement_sprites[0],0x3c,3,sprite_init,sprite_destroy);
  /* pollution_sprite (00447a62, 00447a7c) */
  sprite_init((Sprite *)((i8 *)&pollution_sprite_block.pollution_sprite));
  /* grassland_shield_sprite (00447acd, 00447ae7) */
  sprite_init((Sprite *)((i8 *)&grassland_shield_sprite));
  /* terrain_resource_sprites (00447b38, 00447b52) */
  crt_vector_ctor_iterator(&city_down_arrow_sprite_block.terrain_resource_sprites[0][0],0x3c,0x16,sprite_init,sprite_destroy);
  /* airbase_sprites (00447bba, 00447bd4) */
  crt_vector_ctor_iterator(&airbase_sprites_block.airbase_sprites[0],0x3c,2,sprite_init,sprite_destroy);
  /* caption_close_button_sprite (00447c3c, 00447c56) */
  sprite_init((Sprite *)((i8 *)&caption_close_button_sprite_block.caption_close_button_sprite));
  /* caption_zoom_out_sprite (00447ca7, 00447cc1) */
  sprite_init((Sprite *)((i8 *)&caption_zoom_out_sprite));
  /* caption_zoom_out_btn_sprite (00447d12, 00447d2c) */
  sprite_init((Sprite *)((i8 *)&caption_zoom_out_button_sprite_block.caption_zoom_out_button_sprite));
  /* caption_view_mode_btn_sprite (00447d7d, 00447d97) */
  sprite_init((Sprite *)((i8 *)&caption_view_mode_button_sprite));
  /* scroll_up_button_sprite (00447de8, 00447e02) */
  sprite_init((Sprite *)((i8 *)&scroll_up_button_sprite));
  /* city_down_arrow_sprite (00447e53, 00447e6d) */
  sprite_init((Sprite *)((i8 *)&city_down_arrow_sprite_block.city_down_arrow_sprite));
  /* nuke_anim_sprites (00447ebe, 00447ed8) */
  crt_vector_ctor_iterator(&hill_sprites_block.nuke_anim_sprites[0],0x3c,0xb,sprite_init,sprite_destroy);
  /* sprite_editor_tool_sprites (00447f40, 00447f5a) */
  crt_vector_ctor_iterator(&caption_zoom_out_button_sprite_block.sprite_editor_tool_sprites[0],0x3c,0xf,sprite_init,sprite_destroy);
  /* editor_unit_backdrop_sprite (00447fc2, 00447fdc) */
  sprite_init((Sprite *)((i8 *)&editor_unit_backdrop_sprite));
  /* editor_tile_backdrop_sprite (0044802d, 00448047) */
  sprite_init((Sprite *)((i8 *)&editor_tile_backdrop_sprite_block.editor_tile_backdrop_sprite));
  /* map_cursor_sprite (00448098, 004480b2) */
  sprite_init((Sprite *)((i8 *)&map_cursor_sprite_block.map_cursor_sprite));
  /* unit_shield_sprite (00448103, 0044811d) */
  sprite_init((Sprite *)((i8 *)&unit_shield_sprite));
  /* city_sprites (0044816e, 00448188) */
  crt_vector_ctor_iterator(&gfx_sheet_surface_block.city_sprites[0][0][0],0x3c,0x30,sprite_init,sprite_destroy);
  /* civ_flag_sprites (004481f0, 0044820a) */
  crt_vector_ctor_iterator(&editor_tile_backdrop_sprite_block.civ_flag_sprites.low[0][0],0x3c,0x10,sprite_init,sprite_destroy);
  /* unit_sprites (00448272, 0044828c) */
  crt_vector_ctor_iterator(&pollution_sprite_block.unit_sprites[0],0x3c,0x3f,sprite_init,sprite_destroy);
  /* fortify_overlay_sprites (004482f4, 0044830e) */
  crt_vector_ctor_iterator(&fortify_overlay_sprites_block.fortify_overlay_sprites[0],0x3c,8,sprite_init,sprite_destroy);
  /* citizen_sprites (00448376, 00448390) */
  crt_vector_ctor_iterator(&road_sprites_block.citizen_sprites[0][0],0x3c,0x2c,sprite_init,sprite_destroy);
  /* small_citizen_sprites (004483f8, 00448412) */
  crt_vector_ctor_iterator(&government_sprites_block.small_citizen_sprites[0],0x3c,0xb,sprite_init,sprite_destroy);
  /* resource_shortage_icon_sprites (0044847a, 00448494) */
  crt_vector_ctor_iterator(&war_icon_sprite_block.resource_icon_sprites[0][0],0x3c,6,sprite_init,sprite_destroy);
  /* tax_rate_icon_sprites (004484fc, 00448516) */
  crt_vector_ctor_iterator(&tax_rate_icon_sprites_block.tax_rate_icon_sprites[0],0x3c,3,sprite_init,sprite_destroy);
  /* small_resource_icon_sprites (0044857e, 00448598) */
  crt_vector_ctor_iterator(&small_resource_icon_sprites_block.small_resource_icon_sprites[0],0x3c,3,sprite_init,sprite_destroy);
  /* lux_tax_sci_icon_sprites (00448600, 0044861a) */
  crt_vector_ctor_iterator(&tax_rate_icon_sprites_block.lux_tax_sci_icon_sprites[0],0x3c,3,sprite_init,sprite_destroy);
  /* small_unhappy_icon_sprite (00448682, 0044869c) */
  sprite_init((Sprite *)((i8 *)&small_unhappy_icon_sprite));
  /* unhappy_suppressed_icon_sprite (004486ed, 00448707) */
  sprite_init((Sprite *)((i8 *)&unhappy_suppressed_icon_sprite));
  /* research_flask_sprites (00448758, 00448772) */
  crt_vector_ctor_iterator(&city_down_arrow_sprite_block.research_flask_sprites[0],0x3c,4,sprite_init,sprite_destroy);
  /* global_warming_sprites (004487da, 004487f4) */
  crt_vector_ctor_iterator(&city_down_arrow_sprite_block.global_warming_sprites[0],0x3c,4,sprite_init,sprite_destroy);
  /* icon_misc_sprites (0044885c, 00448876) */
  crt_vector_ctor_iterator(&icon_misc_sprites_block.icon_misc_sprites[0],0x3c,6,sprite_init,sprite_destroy);
  /* icons_unused_tall_sprite (004488de, 004488f8) */
  sprite_init((Sprite *)((i8 *)&icons_unused_tall_sprite));
  /* improvement_icon_sprites (00448949, 00448963) */
  crt_vector_ctor_iterator(&caption_close_button_sprite_block.improvement_icon_sprites[0],0x3c,0x43,sprite_init,sprite_destroy);
  /* advance_cat_icon_sprites (004489cb, 004489e5) */
  crt_vector_ctor_iterator(&government_sprites_block.advance_category_icon_sprites[0][0],0x3c,0x14,sprite_init,sprite_destroy);
  /* explosion_sprites (00448a4d, 00448a67) */
  crt_vector_ctor_iterator(&government_sprites_block.explosion_sprites[0],0x3c,8,sprite_init,sprite_destroy);
  /* map_grid_sprite (00448acf, 00448ae9) */
  sprite_init((Sprite *)((i8 *)&map_grid_sprite));
  /* icons_pair_sprites (00448b3a, 00448b54) */
  crt_vector_ctor_iterator(((i8 *)&icons_pair_sprites_block.icons_pair_sprites),0x3c,4,sprite_init,sprite_destroy);
  /* government_sprites (00448bbc, 00448bd6) */
  crt_vector_ctor_iterator(&government_sprites_block.government_sprites[0],0x3c,7,sprite_init,sprite_destroy);
  /* civ_portrait_sprites (00448c3e, 00448c58) */
  crt_vector_ctor_iterator(&road_sprites_block.civ_portrait_sprites.low[0],0x3c,8,sprite_init,sprite_destroy);
  /* diplo_status_icons (00448cc0, 00448cda) */
  sprite_init((Sprite *)((i8 *)&ceasefire_icon_sprite));
  sprite_init((Sprite *)((i8 *)&peace_treaty_icon_sprite_block.peace_treaty_icon_sprite));
  sprite_init((Sprite *)((i8 *)&war_icon_sprite_block.war_icon_sprite));
  sprite_init((Sprite *)((i8 *)&signal_allied_icon_sprite));
  sprite_init((Sprite *)((i8 *)&diplo_popup_portrait_sprite));
  /* popup_info_icon_sprite (00448d7b, 00448d95) */
  sprite_init((Sprite *)((i8 *)&popup_info_icon_sprite));
  /* tutorial_icon_sprite (00448de6, 00448e00) */
  sprite_init((Sprite *)((i8 *)&tutorial_icon_sprite_block.tutorial_icon_sprite));
  /* window_border_tile_surface (00448e51, 00448e6b) */
  surface_ctor((DibSurface *)((i8 *)&window_border_tile_surface));
  /* panel_texture_surface (00448ebc, 00448ed6) */
  surface_ctor((DibSurface *)((i8 *)&panel_texture_surface));
  /* gfx_sheet_surface (00448f27, 00448f41) */
  surface_ctor((DibSurface *)((i8 *)&gfx_sheet_surface_block.gfx_sheet_surface));
  /* scenario_events (004675b0, 004675ca) */
  new (&unit_types_block.scenario_events, GameNewAt()) ScenarioEvents(50000);
  /* main_frame_wnd (00467620, 0046763a) */
  main_frame_wnd_block.main_frame_wnd.ModalMenuWindow::construct();
  /* menu_handle_654fd4 (0046768b, 004676a5) */
  ((GameMenu *)((i8 *)&civ_saved_cursor_x_block.secondary_menu_handle))->handle_construct();
  /* grey_palette (0046e9d0, 0046e9ea) */
  ((GamePalette *)((i8 *)&grey_palette_block.grey_palette))->init();
  /* scenario_title_surface (00472f10, 00472f2a) */
  surface_ctor((DibSurface *)((i8 *)&scenario_title_surface_block.scenario_title_surface));
  /* map_views (00479d20, 00479d3a) */
  crt_vector_ctor_iterator(((i8 *)&map_views_block.map_views),0x3f0,8,mapview_ctor,mapview_dtor);
  /* scrollbar_66c728 (00479da8, 00479dc2) */
  ((Scrollbar *)((i8 *)&static_scrollbar_1))->construct();
  /* scrollbar_66c768 (00479e13, 00479e2d) */
  ((Scrollbar *)((i8 *)&static_scrollbar_2))->construct();
  /* diffeng (004b08e0, 004b08f5): nothing */
  /* font_size16_bold (004b3ca0, 004b3cba) */
  ((GameFont *)((i8 *)&font_size16_bold_block.font_size16_bold))->init_styled(0,0x10,1);
  /* font_size20 (004b3d11, 004b3d2b) */
  ((GameFont *)((i8 *)&font_size20))->init(0,0x14);
  /* font_size14 (004b3d80, 004b3d9a) */
  ((GameFont *)((i8 *)&font_size14))->init(0,0xe);
  /* font_size16 (004b3def, 004b3e09) */
  ((GameFont *)((i8 *)&font_size16))->init(0,0x10);
  /* font_size24_bold (004b3e5e, 004b3e78) */
  ((GameFont *)((i8 *)&font_size24_bold))->init_styled(0,0x18,1);
  /* font_size30 (004b3ecf, 004b3ee9) */
  ((GameFont *)((i8 *)&font_size30))->init(0,0x1e);
  /* font_size21 (004b3f3e, 004b3f58) */
  ((GameFont *)((i8 *)&font_size21))->init(0,0x15);
  /* font_size24 (004b3fad, 004b3fc7) */
  ((GameFont *)((i8 *)&font_size24))->init(0,0x18);
  /* parley_wnd (004b401c, 004b4036) */
  parley_wnd_block.construct((RECT *)&menu_prefs.parley_wnd_rect);
  /* chat_wnd (004b4092, 004b40ac) */
  chat_wnd_block.construct((RECT *)&menu_prefs.chat_wnd_rect);
  /* editor_text_dlg_wnd (004cc8f0, 004cc90a) */
  ((FrameWindow *)((i8 *)&editor_text_dlg.wnd))->FrameWindow::construct();
  /* editor_text_edit (004cc95b, 004cc975) */
  edit_ctor((EditControl *)((i8 *)&editor_text_edit_block.editor_text_edit));
  /* editor_font (004cc9c6, 004cc9e0) */
  ((GameFont *)((i8 *)&editor_font_block.editor_font))->init(0,0x10);
  /* text_section_index (004db210, 004db225) */
  ((MemBlock *)((i8 *)&text_section_index_pool_block.text_section_index_pool))->construct();
  /* main_menu (004e0140, 004e015a) */
  ((GameMenu *)((i8 *)&main_menu_block.main_menu))->construct(0x1000);
  /* pedia_window (004f3f80, 004f3f9a) */
  new (&pedia_wnd.window, GameNewAt()) PediaWindow;
  /* game_palette (004fa1c0, 004fa1da) */
  ((GamePalette *)((i8 *)&game_palette_block.game_palette))->init();
  /* city_window_font (00500e00, 00500e1a) */
  ((GameFont *)((i8 *)&city_window_font))->init(0,0x10);
  /* city_window_small_font (00500e6f, 00500e89) */
  ((GameFont *)((i8 *)&city_window_small_font))->init(0,10);
  /* city_window (00500ede, 00500ef8) */
  new (&city_wnd.window, GameNewAt()) CityWindow;
  /* city_window_bg_surface (00500f49, 00500f63) */
  surface_ctor((DibSurface *)((i8 *)&city_window_bg_surface));
  /* city_tile_pick_surface (00500fb4, 00500fce) */
  surface_ctor((DibSurface *)((i8 *)&city_tile_pick_surface));
  /* destroyed_civs_text_bg (00514e10, 00514e2a) */
  surface_ctor((DibSurface *)((i8 *)&destroyed_civs_text_bg));
  /* notice_dlg (005190d0, 005190ea) */
  new (&game_section_dialog_block.game_section_dialog, GameNewAt()) Dialog(0x4000);
  /* caption_font (00551ea0, 00551eba) */
  ((GameFont *)((i8 *)&caption_font_block.caption_font))->init(0,0x10);
  /* caption_small_font (00551f0f, 00551f29) */
  ((GameFont *)((i8 *)&caption_small_font_block.caption_small_font))->init(0,10);
  /* ui_text_font (00551f7e, 00551f98) */
  ((GameFont *)((i8 *)&ui_text_font))->init(0,0x10);
  /* setup_picwnd (00559c20, 00559c3a) */
  new (&setup_picwnd_state.window, GameNewAt()) SetupPicWindow;
  /* setup_picwnd_surface (00559c8b, 00559ca5) */
  surface_ctor((DibSurface *)((i8 *)&setup_picwnd_state.surface));
  /* shared_palette (005680a0, 005680ba) */
  ((GamePalette *)((i8 *)&art_palette))->init();
  /* frame_texture_surface (0056810b, 00568125) */
  surface_ctor((DibSurface *)((i8 *)&frame_texture_surface_block.frame_texture_surface));
  /* status_window (00568b00, 00568b1a) */
  ((FrameWindow *)((i8 *)&status_wnd.window))->FrameWindow::construct();
  /* status_info_font (00568b6b, 00568b85) */
  ((GameFont *)((i8 *)&status_wnd.info_font))->init_empty();
  /* status_font (00568bd6, 00568bf0) */
  ((GameFont *)((i8 *)&status_font_block.status_font))->init_empty();
  /* map_label_font (0056b8a0, 0056b8ba) */
  ((GameFont *)((i8 *)&status_window_block.map_label_font))->init_empty();
  /* sprite_sheet_surface (0056f910, 0056f92a) */
  surface_ctor((DibSurface *)((i8 *)&sprite_editor.sprite_sheet_surface));
  /* sprite_editor_orig_sprite (0056f97b, 0056f995) */
  sprite_init((Sprite *)((i8 *)&sprite_editor.orig_sprite));
  /* sprite_editor_result (0056f9e6, 0056fa00) */
  sprite_init((Sprite *)((i8 *)&sprite_editor.result_sprite));
  /* sprite_picker_sprite (0056fa51, 0056fa6b) */
  sprite_init((Sprite *)((i8 *)&sprite_picker_sprite_block.sprite_picker_sprite));
  /* sprite_editor_surface (0056fabc, 0056fad6) */
  surface_ctor((DibSurface *)((i8 *)&sprite_editor.surface));
  /* sprite_editor_window (0056fb27, 0056fb41) */
  ((FrameWindow *)((i8 *)&sprite_editor.window))->FrameWindow::construct();
  /* sprite_picker_window (0056fb92, 0056fbac) */
  new (&sprite_editor.sprite_picker_window, GameNewAt()) SpritePicker;
  /* main_frame_bg_surface (005899f0, 00589a0a) */
  surface_ctor((DibSurface *)((i8 *)&main_frame_bg_surface_block.main_frame_bg_surface));
  /* unit_sound_editor (0058a5b0, 0058a5ca) */
  ((FrameWindow *)((i8 *)&unit_sound_editor.window))->FrameWindow::construct();
  /* net_session (0059a850, 0059a86a) */
  net.construct();
  /* dialog_text_font (0059d190, 0059d1aa) */
  ((GameFont *)((i8 *)&dialog_text_font_obj_block.dialog_text_font_obj))->init_styled(0,0x10,1);
  /* dialog_title_font (0059d201, 0059d21b) */
  ((GameFont *)((i8 *)&dialog_title_font_obj_block.dialog_title_font_obj))->init(0,0x10);
  /* dialog_list_font (0059d270, 0059d28a) */
  ((GameFont *)((i8 *)&dialog_list_font_obj))->init(1,0xe);
  /* dialog_plain_font (0059d2df, 0059d2f9) */
  ((GameFont *)((i8 *)&dialog_plain_font_obj_block.dialog_plain_font_obj))->init(0,0x10);
  /* active_dialog (0059d34e, 0059d363) */
  dialog_state.active = (Dialog *)dlg_style.stack[0];
  /* default_draw_font (005cbed0, 005cbeea) */
  ((GameFont *)((i32 *)&default_draw_font_obj_block.default_draw_font_obj))->init_empty();
  /* dbg_log_file (005d21f0, 005d220a) */
  dbg_log_file_ctor(((i8 *)&default_draw_font_obj_block.dbg_log_file));
  /* err_report_ctx (005dae00, 005dae1a) */
  new (&err_report_ctx_block.err_report_ctx, GameNewAt()) ErrorContext;
  _atexit(game_statics_destruct);
  return;
}

/* (port) At exit (atexit): the objects destroyed in the reverse order of
   their construction, as the original's atexit list destroyed them. */
extern "C" void game_statics_destruct(void)
{
  /* err_report_ctx */
  ((ErrorContext *)((i8 *)&err_report_ctx_block.err_report_ctx))->~ErrorContext();
  /* dbg_log_file */
  dbg_log_close();
  /* default_draw_font */
  ((GameFont *)((i32 *)&default_draw_font_obj_block.default_draw_font_obj))->destroy();
  /* dialog_plain_font */
  ((GameFont *)((i8 *)&dialog_plain_font_obj_block.dialog_plain_font_obj))->destroy();
  /* dialog_list_font */
  ((GameFont *)((i8 *)&dialog_list_font_obj))->destroy();
  /* dialog_title_font */
  ((GameFont *)((i8 *)&dialog_title_font_obj_block.dialog_title_font_obj))->destroy();
  /* dialog_text_font */
  ((GameFont *)((i8 *)&dialog_text_font_obj_block.dialog_text_font_obj))->destroy();
  /* net_session */
  net.destruct();
  /* unit_sound_editor */
  ((FrameWindow *)((i8 *)&unit_sound_editor.window))->FrameWindow::destruct();
  /* main_frame_bg_surface */
  surface_dtor((DibSurface *)((i8 *)&main_frame_bg_surface_block.main_frame_bg_surface));
  /* sprite_picker_window */
  ((SpritePicker *)((i8 *)&sprite_editor.sprite_picker_window))->~SpritePicker();
  /* sprite_editor_window */
  ((FrameWindow *)((i8 *)&sprite_editor.window))->FrameWindow::destruct();
  /* sprite_editor_surface */
  surface_dtor((DibSurface *)((i8 *)&sprite_editor.surface));
  /* sprite_picker_sprite */
  sprite_destroy((Sprite *)((i8 *)&sprite_picker_sprite_block.sprite_picker_sprite));
  /* sprite_editor_result */
  sprite_destroy((Sprite *)((i8 *)&sprite_editor.result_sprite));
  /* sprite_editor_orig_sprite */
  sprite_destroy((Sprite *)((i8 *)&sprite_editor.orig_sprite));
  /* sprite_sheet_surface */
  surface_dtor((DibSurface *)((i8 *)&sprite_editor.sprite_sheet_surface));
  /* map_label_font */
  ((GameFont *)((i8 *)&status_window_block.map_label_font))->destroy();
  /* status_font */
  ((GameFont *)((i8 *)&status_font_block.status_font))->destroy();
  /* status_info_font */
  ((GameFont *)((i8 *)&status_wnd.info_font))->destroy();
  /* status_window */
  ((FrameWindow *)((i8 *)&status_wnd.window))->FrameWindow::destruct();
  /* frame_texture_surface */
  surface_dtor((DibSurface *)((i8 *)&frame_texture_surface_block.frame_texture_surface));
  /* shared_palette */
  ((GamePalette *)((i8 *)&art_palette))->destroy();
  /* setup_picwnd_surface */
  surface_dtor((DibSurface *)((i8 *)&setup_picwnd_state.surface));
  /* setup_picwnd */
  ((SetupPicWindow *)((i8 *)&setup_picwnd_state.window))->~SetupPicWindow();
  /* ui_text_font */
  ((GameFont *)((i8 *)&ui_text_font))->destroy();
  /* caption_small_font */
  ((GameFont *)((i8 *)&caption_small_font_block.caption_small_font))->destroy();
  /* caption_font */
  ((GameFont *)((i8 *)&caption_font_block.caption_font))->destroy();
  /* notice_dlg */
  ((Dialog *)((i8 *)&game_section_dialog_block.game_section_dialog))->~Dialog();
  /* destroyed_civs_text_bg */
  surface_dtor((DibSurface *)((i8 *)&destroyed_civs_text_bg));
  /* city_tile_pick_surface */
  surface_dtor((DibSurface *)((i8 *)&city_tile_pick_surface));
  /* city_window_bg_surface */
  surface_dtor((DibSurface *)((i8 *)&city_window_bg_surface));
  /* city_window */
  ((CityWindow *)((i8 *)&city_wnd.window))->~CityWindow();
  /* city_window_small_font */
  ((GameFont *)((i8 *)&city_window_small_font))->destroy();
  /* city_window_font */
  ((GameFont *)((i8 *)&city_window_font))->destroy();
  /* game_palette */
  ((GamePalette *)((i8 *)&game_palette_block.game_palette))->destroy();
  /* pedia_window */
  ((PediaWindow *)((i8 *)&pedia_wnd.window))->~PediaWindow();
  /* main_menu */
  ((GameMenu *)((i8 *)&main_menu_block.main_menu))->destruct();
  /* editor_font */
  ((GameFont *)((i8 *)&editor_font_block.editor_font))->destroy();
  /* editor_text_edit */
  edit_dtor((EditControl *)((i8 *)&editor_text_edit_block.editor_text_edit));
  /* editor_text_dlg_wnd */
  ((FrameWindow *)((i8 *)&editor_text_dlg.wnd))->FrameWindow::destruct();
  /* chat_wnd */
  chat_wnd_block.destruct();
  /* parley_wnd */
  parley_wnd_block.destruct();
  /* font_size24 */
  ((GameFont *)((i8 *)&font_size24))->destroy();
  /* font_size21 */
  ((GameFont *)((i8 *)&font_size21))->destroy();
  /* font_size30 */
  ((GameFont *)((i8 *)&font_size30))->destroy();
  /* font_size24_bold */
  ((GameFont *)((i8 *)&font_size24_bold))->destroy();
  /* font_size16 */
  ((GameFont *)((i8 *)&font_size16))->destroy();
  /* font_size14 */
  ((GameFont *)((i8 *)&font_size14))->destroy();
  /* font_size20 */
  ((GameFont *)((i8 *)&font_size20))->destroy();
  /* font_size16_bold */
  ((GameFont *)((i8 *)&font_size16_bold_block.font_size16_bold))->destroy();
  /* scrollbar_66c768 */
  ((Scrollbar *)((i8 *)&static_scrollbar_2))->destruct();
  /* scrollbar_66c728 */
  ((Scrollbar *)((i8 *)&static_scrollbar_1))->destruct();
  /* map_views */
  crt_vector_dtor_iterator(((i8 *)&map_views_block.map_views),0x3f0,8,mapview_dtor);
  /* scenario_title_surface */
  surface_dtor((DibSurface *)((i8 *)&scenario_title_surface_block.scenario_title_surface));
  /* grey_palette */
  ((GamePalette *)((i8 *)&grey_palette_block.grey_palette))->destroy();
  /* menu_handle_654fd4 */
  ((GameMenu *)((i8 *)&civ_saved_cursor_x_block.secondary_menu_handle))->handle_destruct();
  /* main_frame_wnd */
  main_frame_wnd_block.main_frame_wnd.ModalMenuWindow::destruct();
  /* scenario_events */
  ((ScenarioEvents *)((i8 *)&unit_types_block.scenario_events))->~ScenarioEvents();
  /* gfx_sheet_surface */
  surface_dtor((DibSurface *)((i8 *)&gfx_sheet_surface_block.gfx_sheet_surface));
  /* panel_texture_surface */
  surface_dtor((DibSurface *)((i8 *)&panel_texture_surface));
  /* window_border_tile_surface */
  surface_dtor((DibSurface *)((i8 *)&window_border_tile_surface));
  /* tutorial_icon_sprite */
  sprite_destroy((Sprite *)((i8 *)&tutorial_icon_sprite_block.tutorial_icon_sprite));
  /* popup_info_icon_sprite */
  sprite_destroy((Sprite *)((i8 *)&popup_info_icon_sprite));
  /* diplo_status_icons */
  sprite_destroy((Sprite *)((i8 *)&diplo_popup_portrait_sprite));
  sprite_destroy((Sprite *)((i8 *)&signal_allied_icon_sprite));
  sprite_destroy((Sprite *)((i8 *)&war_icon_sprite_block.war_icon_sprite));
  sprite_destroy((Sprite *)((i8 *)&peace_treaty_icon_sprite_block.peace_treaty_icon_sprite));
  sprite_destroy((Sprite *)((i8 *)&ceasefire_icon_sprite));
  /* civ_portrait_sprites */
  crt_vector_dtor_iterator(&road_sprites_block.civ_portrait_sprites[0],0x3c,8,sprite_destroy);
  /* government_sprites */
  crt_vector_dtor_iterator(&government_sprites_block.government_sprites[0],0x3c,7,sprite_destroy);
  /* icons_pair_sprites */
  crt_vector_dtor_iterator(((i8 *)&icons_pair_sprites_block.icons_pair_sprites),0x3c,4,sprite_destroy);
  /* map_grid_sprite */
  sprite_destroy((Sprite *)((i8 *)&map_grid_sprite));
  /* explosion_sprites */
  crt_vector_dtor_iterator(&government_sprites_block.explosion_sprites[0],0x3c,8,sprite_destroy);
  /* advance_cat_icon_sprites */
  crt_vector_dtor_iterator(&government_sprites_block.advance_category_icon_sprites[0][0],0x3c,0x14,sprite_destroy);
  /* improvement_icon_sprites */
  crt_vector_dtor_iterator(&caption_close_button_sprite_block.improvement_icon_sprites[0],0x3c,0x43,sprite_destroy);
  /* icons_unused_tall_sprite */
  sprite_destroy((Sprite *)((i8 *)&icons_unused_tall_sprite));
  /* icon_misc_sprites */
  crt_vector_dtor_iterator(&icon_misc_sprites_block.icon_misc_sprites[0],0x3c,6,sprite_destroy);
  /* global_warming_sprites */
  crt_vector_dtor_iterator(&city_down_arrow_sprite_block.global_warming_sprites[0],0x3c,4,sprite_destroy);
  /* research_flask_sprites */
  crt_vector_dtor_iterator(&city_down_arrow_sprite_block.research_flask_sprites[0],0x3c,4,sprite_destroy);
  /* unhappy_suppressed_icon_sprite */
  sprite_destroy((Sprite *)((i8 *)&unhappy_suppressed_icon_sprite));
  /* small_unhappy_icon_sprite */
  sprite_destroy((Sprite *)((i8 *)&small_unhappy_icon_sprite));
  /* lux_tax_sci_icon_sprites */
  crt_vector_dtor_iterator(&tax_rate_icon_sprites_block.lux_tax_sci_icon_sprites[0],0x3c,3,sprite_destroy);
  /* small_resource_icon_sprites */
  crt_vector_dtor_iterator(&small_resource_icon_sprites_block.small_resource_icon_sprites[0],0x3c,3,sprite_destroy);
  /* tax_rate_icon_sprites */
  crt_vector_dtor_iterator(&tax_rate_icon_sprites_block.tax_rate_icon_sprites[0],0x3c,3,sprite_destroy);
  /* resource_shortage_icon_sprites */
  crt_vector_dtor_iterator(&war_icon_sprite_block.resource_icon_sprites[0][0],0x3c,6,sprite_destroy);
  /* small_citizen_sprites */
  crt_vector_dtor_iterator(&government_sprites_block.small_citizen_sprites[0],0x3c,0xb,sprite_destroy);
  /* citizen_sprites */
  crt_vector_dtor_iterator(&road_sprites_block.citizen_sprites[0][0],0x3c,0x2c,sprite_destroy);
  /* fortify_overlay_sprites */
  crt_vector_dtor_iterator(&fortify_overlay_sprites_block.fortify_overlay_sprites[0],0x3c,8,sprite_destroy);
  /* unit_sprites */
  crt_vector_dtor_iterator(&pollution_sprite_block.unit_sprites[0],0x3c,0x3f,sprite_destroy);
  /* civ_flag_sprites */
  crt_vector_dtor_iterator(&editor_tile_backdrop_sprite_block.civ_flag_sprites.low[0][0],0x3c,0x10,sprite_destroy);
  /* city_sprites */
  crt_vector_dtor_iterator(&gfx_sheet_surface_block.city_sprites[0][0][0],0x3c,0x30,sprite_destroy);
  /* unit_shield_sprite */
  sprite_destroy((Sprite *)((i8 *)&unit_shield_sprite));
  /* map_cursor_sprite */
  sprite_destroy((Sprite *)((i8 *)&map_cursor_sprite_block.map_cursor_sprite));
  /* editor_tile_backdrop_sprite */
  sprite_destroy((Sprite *)((i8 *)&editor_tile_backdrop_sprite_block.editor_tile_backdrop_sprite));
  /* editor_unit_backdrop_sprite */
  sprite_destroy((Sprite *)((i8 *)&editor_unit_backdrop_sprite));
  /* sprite_editor_tool_sprites */
  crt_vector_dtor_iterator(&caption_zoom_out_button_sprite_block.sprite_editor_tool_sprites[0],0x3c,0xf,sprite_destroy);
  /* nuke_anim_sprites */
  crt_vector_dtor_iterator(&hill_sprites_block.nuke_anim_sprites[0],0x3c,0xb,sprite_destroy);
  /* city_down_arrow_sprite */
  sprite_destroy((Sprite *)((i8 *)&city_down_arrow_sprite_block.city_down_arrow_sprite));
  /* scroll_up_button_sprite */
  sprite_destroy((Sprite *)((i8 *)&scroll_up_button_sprite));
  /* caption_view_mode_btn_sprite */
  sprite_destroy((Sprite *)((i8 *)&caption_view_mode_button_sprite));
  /* caption_zoom_out_btn_sprite */
  sprite_destroy((Sprite *)((i8 *)&caption_zoom_out_button_sprite_block.caption_zoom_out_button_sprite));
  /* caption_zoom_out_sprite */
  sprite_destroy((Sprite *)((i8 *)&caption_zoom_out_sprite));
  /* caption_close_button_sprite */
  sprite_destroy((Sprite *)((i8 *)&caption_close_button_sprite_block.caption_close_button_sprite));
  /* airbase_sprites */
  crt_vector_dtor_iterator(&airbase_sprites_block.airbase_sprites[0],0x3c,2,sprite_destroy);
  /* terrain_resource_sprites */
  crt_vector_dtor_iterator(&city_down_arrow_sprite_block.terrain_resource_sprites[0][0],0x3c,0x16,sprite_destroy);
  /* grassland_shield_sprite */
  sprite_destroy((Sprite *)((i8 *)&grassland_shield_sprite));
  /* pollution_sprite */
  sprite_destroy((Sprite *)((i8 *)&pollution_sprite_block.pollution_sprite));
  /* land_improvement_sprites */
  crt_vector_dtor_iterator(&land_improvement_sprites_block.land_improvement_sprites[0],0x3c,3,sprite_destroy);
  /* road_sprites */
  crt_vector_dtor_iterator(&road_sprites_block.road_sprites[0],0x3c,0x12,sprite_destroy);
  /* river_mouth_sprites */
  crt_vector_dtor_iterator(&tile_pick_mask_sprite_block.river_mouth_sprites[0],0x3c,4,sprite_destroy);
  /* coast_quarter_sprites */
  crt_vector_dtor_iterator(&tutorial_icon_sprite_block.coast_quarter_sprites[0][0],0x3c,0x20,sprite_destroy);
  /* unexplored_tile_sprite */
  sprite_destroy((Sprite *)((i8 *)&unexplored_tile_sprite));
  /* tile_direction_mask_sprite */
  sprite_destroy((Sprite *)((i8 *)&tile_direction_mask_sprite));
  /* tile_pick_mask_sprite */
  sprite_destroy((Sprite *)((i8 *)&tile_pick_mask_sprite_block.tile_pick_mask_sprite));
  /* unused_sprite_pair */
  crt_vector_dtor_iterator(&war_icon_sprite_block.unused_sprite_pair[0],0x3c,2,sprite_destroy);
  /* hut_sprite */
  sprite_destroy((Sprite *)((i8 *)&hut_sprite));
  /* hill_sprites */
  crt_vector_dtor_iterator(&hill_sprites_block.hill_sprites[0],0x3c,0x10,sprite_destroy);
  /* mountain_sprites */
  crt_vector_dtor_iterator(&mountain_sprites[0],0x3c,0x10,sprite_destroy);
  /* forest_sprites */
  crt_vector_dtor_iterator(&forest_sprites[0],0x3c,0x10,sprite_destroy);
  /* river_sprites */
  crt_vector_dtor_iterator(&icon_misc_sprites_block.river_sprites[0],0x3c,0x10,sprite_destroy);
  /* terrain_dither_sprites */
  crt_vector_dtor_iterator(&map_cursor_sprite_block.terrain_dither_sprites[0][0],0x3c,0x34,sprite_destroy);
  /* terrain_base_sprites */
  crt_vector_dtor_iterator(&terrain_base_sprites_block.terrain_base_sprites[0],0x3c,0xb,sprite_destroy);
  /* tiles_dll */
  ((DllHandle *)((i8 *)&tiles_dll_block.tiles_dll))->free();
  /* casualty_window */
  ((PictureWindow *)((i8 *)&casualty.window))->~PictureWindow();
  /* advisor_window */
  ((PictureWindow *)((i8 *)&advisor_state.window))->~PictureWindow();
  /* advisor_button_font */
  ((GameFont *)((i8 *)&advisor_button_font_block.advisor_button_font))->destroy();
  /* civ_rating_title_font */
  ((GameFont *)((i8 *)&civ_rating_title_font_block.civ_rating_title_font))->destroy();
  /* advisor_bold_font */
  ((GameFont *)((i8 *)&advisor_bold_font))->destroy();
  /* hall_of_fame_font */
  ((GameFont *)((i8 *)&advisor_window_block.hall_of_fame_font))->destroy();
  /* advisor_font */
  ((GameFont *)((i8 *)&advisor_font_block.advisor_font))->destroy();
  /* credits_font */
  ((GameFont *)((i8 *)&credits_font_block.credits_font))->destroy();
  /* setup_backdrop_surface */
  surface_dtor((DibSurface *)((i8 *)&minimap_window_block.setup_backdrop_surface));
  /* minimap_window */
  ((FrameWindow *)((i8 *)&minimap_state.window))->FrameWindow::destruct();
  plat_log("statics: destroyed\n");
  return;
}
