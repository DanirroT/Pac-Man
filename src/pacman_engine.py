from __future__ import annotations
from src import (Overlays, Screens, Directions,
                 Coordinates, CoordinatesFloat, s_round,
                 PMArgs, CloseProgram, GhostState,
                 WindowedVisualizer, Maze, get_from_json_file)
from typing import TYPE_CHECKING
import json
import pygame
from time import time
from math import isclose

if TYPE_CHECKING:
    from pygame.event import Event


class PacMan:

    args: PMArgs
    maze: Maze
    highscore: list[tuple[str, int]]
    player_name: str = ""

    current_screen: Screens
    overlay: Overlays | None
    visualizer: WindowedVisualizer

    control: bool
    space: bool
    space_timer: float | None

    def __init__(self, args: PMArgs) -> None:
        self.args = args

        self.load_highscore()

        self.visualizer = WindowedVisualizer()

        self.maze = Maze(self.args)

    def load_highscore(self) -> None:
        try:
            self.highscore = [(n, s) for n, s in (
                get_from_json_file(self.args.highscore_filename))]
        except FileNotFoundError:
            with open(self.args.highscore_filename, "x"):
                pass
            self.highscore = []

    def add_highscore(self, name: str, score: int) -> None:
        self.highscore.append((name, score))
        self.highscore.sort(key=lambda x: x[1], reverse=True)

    def save_highscore(self) -> None:

        with open(self.args.highscore_filename, "w") as file:
            json.dump(self.highscore[:10], file, indent=4)

    def run_program(self) -> None:
        # print("Start Sim")
        # self.visualizer.screen.blit(self.visualizer.background, (0, 0))

        # input()
        # terminal_clear()

        self.visualizer.show_start(self.highscore)
        self.current_screen = Screens.START

        tick_rate = 30

        self.control = False
        self.space = False
        self.overlay = None
        self.space_timer = None
        try:

            while True:
                self.visualizer.clock.tick(tick_rate)
                frame_step = self.visualizer.clock.get_rawtime()

                self.basic_game_functions()

                if (self.current_screen == Screens.GAME and  # pyright: ignore
                        not self.overlay and frame_step):

                    if self.maze.player is None:
                        continue

                    if self.is_close_int(self.maze.player.pos.x):
                        self.maze.player.pos = CoordinatesFloat(
                            s_round(self.maze.player.pos.x),
                            self.maze.player.pos.y)

                    if self.is_close_int(self.maze.player.pos.y):
                        self.maze.player.pos = CoordinatesFloat(
                            self.maze.player.pos.x,
                            s_round(self.maze.player.pos.y))

                    current_cell = self.maze.maze.maze[
                        s_round(self.maze.player.pos.y)][
                            s_round(self.maze.player.pos.x)]

                    # if not self.overlay:
                    #   -  print(
                    #         self.maze.player.pos, self.maze.player.dir,
                    #         (self.maze.player.dir_queue
                    #          if self.maze.player.dir_queue else None),
                    #         self.is_close_int(self.maze.player.pos.x),
                    #         self.is_close_int(self.maze.player.pos.y),
                    #         current_cell.state,
                    #         end="")

                    if (self.is_close_int_coords(self.maze.player.pos)):
                        self.maze.player.change_dir(current_cell)

                    self.maze.player.move(
                        (5/(tick_rate)), current_cell.walls
                        if (self.is_close_int_coords(self.maze.player.pos))
                        else None)

                    for ghost in self.maze.ghosts:
                        ghost.update(self.maze.maze, self.maze.player,
                                     5 / tick_rate, 1 / tick_rate)

                    self.detect_obj_collisions()

                    self.maze.player.update_sprite_state()
                    for ghost in self.maze.ghosts:
                        ghost.update_sprite_state()

                    self.visualizer.update_display(self.current_screen)

                    if self.space_timer:
                        print("Space Timer:", time() - self.space_timer)

                    if self.space and self.space_timer:
                        if (time() - self.space_timer) > 2:
                            self.next_game()
                            self.space = False
                            self.space_timer = None

                    # print()

        except CloseProgram:
            self.visualizer.terminate()

    def basic_game_functions(self) -> None:
        resize = False
        for event in pygame.event.get():
            if event.type in [pygame.MOUSEMOTION, pygame.TEXTINPUT]:
                continue
            else:
                # print(event)
                pass

            if (event.type == pygame.QUIT):
                raise CloseProgram
            elif event.type == pygame.KEYUP:
                if event.key == pygame.K_LCTRL:
                    self.control = False
                    continue
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_LCTRL:
                    self.control = True
                    continue
                if (self.control and event.key == pygame.K_c):
                    raise KeyboardInterrupt

            elif ((event.type == pygame.VIDEORESIZE)
                    and not resize):
                # or event.type == pygame.WINDOWSIZECHANGED

                # print("VIDEORESIZE", event.w, event.h)
                # print()
                self.visualizer.update_display(
                    self.current_screen, Coordinates(event.w, event.h))
                # keep pause overlay visible
                if self.overlay:
                    self.visualizer.overlay(self.overlay)
                resize = True
                continue

            else:
                continue

            if self.current_screen in [Screens.START,
                                       Screens.LOSE,
                                       Screens.WIN]:
                self.process_menu_events(event)
            elif self.current_screen in [Screens.SCORING]:
                self.process_scoring_events(event)
            else:
                self.process_game_events(event)

    def process_menu_events(self, event: Event) -> None:

        if event.type == pygame.KEYDOWN:
            if (event.key == pygame.K_RETURN):
                if self.current_screen == Screens.LOSE:
                    self.current_screen = Screens.SCORING
                    self.player_name = ""
                    self.visualizer.update_display(self.current_screen)
                    return
                if self.current_screen == Screens.START:
                    self.maze.current_map = -1
                self.next_game()
            elif (event.key == pygame.K_ESCAPE and
                  self.current_screen == Screens.START):
                raise CloseProgram

    def process_scoring_events(self, event: Event) -> None:

        if event.type == pygame.KEYDOWN:

            if (event.key == pygame.K_ESCAPE):
                self.player_name = ""
                self.maze.score = 0
                self.current_screen = Screens.START

            elif (event.key == pygame.K_RETURN):
                if self.player_name:
                    self.add_highscore(self.player_name, self.maze.score)
                self.player_name = ""
                self.maze.score = 0
                self.current_screen = Screens.START

            elif (event.key == pygame.K_BACKSPACE):
                self.player_name = self.player_name[:-1]
            else:
                self.player_name += event.unicode

            if self.current_screen == Screens.START:
                # print("Start")
                # print(self.highscore)
                self.visualizer.show_start(self.highscore)
            else:
                # print("continue")
                self.visualizer.update_display(
                    self.current_screen, player_name=self.player_name)

    def process_game_events(self, event: Event) -> None:

        if self.maze.player is None:
            return

        if event.type == pygame.KEYDOWN:
            if (event.key == pygame.K_ESCAPE):
                if not self.overlay:
                    self.overlay = Overlays.PAUSE
                    self.visualizer.overlay(self.overlay)
                else:
                    self.visualizer.update_display(self.current_screen)
                    self.overlay = None
                    return
            if self.overlay == Overlays.PAUSE:
                if (event.key == pygame.K_RETURN):
                    self.visualizer.update_display(self.current_screen)
                    self.overlay = None
                return
            if self.overlay == Overlays.STARTING:
                self.visualizer.update_display(self.current_screen)
                self.overlay = None
                return

            if (event.key == pygame.K_w or event.key == pygame.K_UP):
                self.maze.player.handle_input(Directions.UP)
                # self.maze.player.pos = (
                #     CoordinatesFloat(self.maze.player.pos.x,
                #                      self.maze.player.pos.y - 1))
            elif (event.key == pygame.K_d or event.key == pygame.K_RIGHT):
                self.maze.player.handle_input(Directions.RIGHT)
                # self.maze.player.pos = (
                #     CoordinatesFloat(self.maze.player.pos.x + 1,
                #                      self.maze.player.pos.y))
            elif (event.key == pygame.K_s or event.key == pygame.K_DOWN):
                self.maze.player.handle_input(Directions.DOWN)
                # self.maze.player.pos = (
                #     CoordinatesFloat(self.maze.player.pos.x,
                #                      self.maze.player.pos.y + 1))
            elif (event.key == pygame.K_a or event.key == pygame.K_LEFT):
                self.maze.player.handle_input(Directions.LEFT)
                # self.maze.player.pos = (
                #     CoordinatesFloat(self.maze.player.pos.x - 1,
                #                      self.maze.player.pos.y))

            elif (event.key == pygame.K_p):
                self.maze.player.wall_phase = not self.maze.player.wall_phase

            elif (event.key == pygame.K_i):
                self.maze.player.invincibility = (
                    not self.maze.player.invincibility)

            elif (event.key == pygame.K_o):
                self.maze.player.extra_speed = not self.maze.player.extra_speed

            elif (event.key == pygame.K_l):
                self.maze.player.lives += 1

            #
            elif (event.key == pygame.K_f):
                for ghost in self.maze.ghosts:
                    ghost.frozen = not ghost.frozen

            elif (event.key == pygame.K_SPACE):
                self.space = True
                self.space_timer = time()

            elif (event.key == pygame.K_n):
                # Skip level
                self.maze.pacgum.clear()
                self.maze.supergum.clear()

        elif event.type == pygame.KEYUP:
            if (event.key == pygame.K_SPACE):
                self.space = False
                self.space_timer = None

    def next_game(self) -> None:

        self.current_screen = Screens.GAME
        if self.maze.player is None:
            player_lives = self.args.lives
        else:
            player_lives = self.maze.player.lives
        try:
            self.maze.load_next_map(player_lives)
            # self.maze.get_wall_less()
            self.visualizer.get_maze(self.maze)
            self.visualizer.update_display(self.current_screen,
                                           True)
            self.overlay = Overlays.STARTING
            self.visualizer.overlay(Overlays.STARTING)
        except IndexError:
            self.current_screen = Screens.SCORING
            self.player_name = ""
            self.visualizer.update_display(self.current_screen)
            return

    def detect_obj_collisions(self) -> None:

        if self.maze.player is None:
            return

        for ghost in self.maze.ghosts:
            if (pow(ghost.pos.x - self.maze.player.pos.x, 2) +
                    pow(ghost.pos.y - self.maze.player.pos.y, 2) < 0.5):
                # Scenario depend on ghost state (ghost.py,
                #                                 tried to make life easier):
                # edible -> eaten, scored once
                # chasing -> costs a life;
                #   eaten ghosts are harmless while return to respawn
                if ghost.state == GhostState.FRIGHTENED:
                    ghost.die()
                    self.maze.score += self.args.points_per_ghost
                elif (ghost.state == GhostState.CHASE
                        and not self.maze.player.invincibility):
                    self.visualizer.death_animation()
                    self.maze.player.lives -= 1
                    if self.maze.player.lives <= 0:
                        self.current_screen = Screens.LOSE
                    else:
                        self.maze.player.reset()
                        # Ghosts go back to corners
                        for other in self.maze.ghosts:
                            other.reset()
                        self.overlay = Overlays.STARTING
                    return

                # ORIGINAL IN CASE
                # if self.maze.player.supergum_power:
                #     ghost.die()
                #     self.maze.score += self.args.points_per_ghost
                # elif not self.maze.player.invincibility:
                #     self.maze.player.lives -= 1
                #     if self.maze.player.lives <= 0:
                #         self.current_screen = Screens.LOSE
                #     else:
                #         self.maze.player.reset()
                #     return

        if len(self.maze.pacgum):
            for pacgum in self.maze.pacgum.copy():
                if (pow(pacgum.x - self.maze.player.pos.x, 2) +
                        pow(pacgum.y - self.maze.player.pos.y, 2) < (1/100)):
                    self.maze.pacgum.remove(pacgum)
                    self.maze.score += self.args.points_per_pacgum

        if len(self.maze.supergum):
            for supergum in self.maze.supergum.copy():
                if (pow(supergum.x - self.maze.player.pos.x, 2) +
                        pow(supergum.y - self.maze.player.pos.y, 2) < (1/16)):
                    self.maze.supergum.remove(supergum)
                    self.maze.score += self.args.points_per_super_pacgum
                    # ghost becomes edible; timer runs out alone
                    for ghost in self.maze.ghosts:
                        ghost.frighten()
                    # ORIGINAL
                    # self.maze.player.supergum_power = True

        # if len(self.maze.pacgum) == 0:
        if len(self.maze.supergum) + len(self.maze.pacgum) == 0:
            self.current_screen = Screens.WIN

    @staticmethod
    def is_close_int(n: float) -> bool:
        return isclose(n, s_round(n), abs_tol=0.001)

    @staticmethod
    def is_close_int_coords(coords: Coordinates | CoordinatesFloat) -> bool:
        return (isclose(coords.x, s_round(coords.x), abs_tol=0.001) and
                isclose(coords.y, s_round(coords.y), abs_tol=0.001))
