import os
from typing import List
import cv2

import jax
import jax.numpy as jnp
import numpy as np

from examples.galaxea_task.config import DefaultTrainingConfig


class GalaxeaUSBEnvConfig:
    """
    usb_pick_insertion_single 的硬件与物理配置。

    目标：
    1. 使用统一底层 env（GalaxeaArmEnv / 兼容名 GalaxeaDualArmEnv）
    2. 当前任务切到单臂模式
    3. 控制右臂
    4. 三个相机全部保留
    """

    # ==============================
    # 0. 单 / 双臂模式配置
    # ==============================
    ARM_MODE = "single"
    ARM_SIDE = "right"

    # ==============================
    # 1. 单臂 reset 位姿
    # 说明：
    # 统一 env 在 single 模式下优先读取 RESET_POSE
    # ==============================
    RESET_POSE = np.array([0.41774907445156195, -0.25200100000000003, 0.012723447389100126, 7.697375045982823e-05,-0.7235532515928197, -7.34328254905007e-05, 0.6902685570067056], dtype=np.float32)

    # 为兼容旧逻辑，保留双臂字段也无妨
    RESET_L = np.array([0.2, 0.25, -0.3, 0.0, 0.0, 0.0, 1.0], dtype=np.float32)
    RESET_R = np.array([0.41774907445156195, -0.25200100000000003, 0.012723447389100126, 7.697375045982823e-05,-0.7235532515928197, -7.34328254905007e-05, 0.6902685570067056], dtype=np.float32)

    RANDOM_RESET = True
    RANDOM_XY_RANGE = 0.01

    # ==============================
    # 2. Env 基础运行参数
    # ==============================
    HZ = 15
    DISPLAY_IMAGES = True
    MAX_EPISODE_LENGTH = 1500

    # ==============================
    # 3. 图像 / 显示配置
    # 三相机全部保留
    # ==============================
    ENV_IMAGE_KEYS = ["head_rgb", "left_wrist_rgb", "right_wrist_rgb"]
    DISPLAY_IMAGE_KEYS = ["left_wrist_rgb", "head_rgb", "right_wrist_rgb"]
    IMAGE_OBS_SIZE = (128, 128)

    DISPLAY_WINDOW_NAME = "Galaxea Vision Monitor"
    DISPLAY_WINDOW_SIZE = (1400, 500)
    DISPLAY_FRAME_SIZE = (1152, 384)

    HEAD_CAMERA_KEY = "head_rgb"

    # ==============================
    # 4. 相机硬件配置
    # ==============================
    REALSENSE_CAMERAS = {
        "left_wrist_rgb": {
            "serial_number": "230322270950",
            "dim": (640, 480),
            "fps": 15,
        },
        "right_wrist_rgb": {
            "serial_number": "230322271216",
            "dim": (640, 480),
            "fps": 15,
        },
    }

    HEAD_CAMERA = {
        "device_index": 2,   #v4l2-ctl --list-devices查询
        "api": cv2.CAP_V4L2,
        "fourcc": "MJPG",
        "frame_width": 1344,
        "frame_height": 376,
        "fps": 15,
        "name": "head_rgb",
        "split_left_half": True,
    }

    # ==============================
    # 5. 动作缩放
    # ==============================
    POS_SCALE = 0.01
    ROT_SCALE = 0.05

    # ==============================
    # 6. 安全工作空间限位
    # ==============================
    XYZ_LIMIT_LOW = np.array([0.1, -0.5, -0.5], dtype=np.float64)
    XYZ_LIMIT_HIGH = np.array([0.5, 0.5, 0.5], dtype=np.float64)

    RPY_LIMIT_LOW = np.array([-np.pi, -np.pi, -np.pi], dtype=np.float64)
    RPY_LIMIT_HIGH = np.array([np.pi, np.pi, np.pi], dtype=np.float64)

    # ==============================
    # 7. ROS2 发布配置
    # 单臂右臂任务只保留右臂发布
    # ==============================
    robot_config = {
        "hardware": "R1_PRO",
        "enable_publish": [
            "right_ee_pose",
            "right_gripper",
        ],
    }

    def __getitem__(self, key):
        if key == "robot":
            return self.robot_config
        raise KeyError(key)


class GalaxeaUSBTrainConfig(DefaultTrainingConfig):
    """USB 单臂任务训练配置与环境装配入口。"""

    # ==============================
    # 8. 训练超参数
    # ==============================
    agent: str = "sac"
    max_traj_length: int = 100
    batch_size: int = 256
    cta_ratio: int = 2
    discount: float = 0.98

    max_steps: int = 1_000_000
    replay_buffer_capacity: int = 200_000
    random_steps: int = 0
    training_starts: int = 100
    steps_per_update: int = 50

    log_period: int = 10
    eval_period: int = 2000
    checkpoint_period: int = 2000
    buffer_period: int = 1000

    # ==============================
    # 9. 观测 / 编码配置
    # 三相机保留；本体状态只保留右臂
    # ==============================
    image_keys: List[str] = ["head_rgb", "left_wrist_rgb", "right_wrist_rgb"]

    # 单臂右臂任务更建议分类器关注 head + right wrist
    classifier_keys: List[str] = ["head_rgb", "right_wrist_rgb"]

    proprio_keys: List[str] = [
        "right_ee_pose",
        "right_gripper",
    ]

    encoder_type: str = "resnet-pretrained"
    setup_mode: str = "single-arm-learned-gripper"

    # ==============================
    # 10. 环境装配
    # 说明：
    # 1. 这里默认你后面会让 wrapper_single 使用统一底层 env
    # 2. 暂时只改 config，不替你改 wrapper 文件本体
    # ==============================
    def get_environment(
        self,
        fake_env: bool = False,
        save_video: bool = False,
        classifier: bool = False,
        use_vr: bool = True,
    ):
        if fake_env:
            return None

        # 这里改成 single 目录下对应的 wrapper
        from examples.galaxea_task.usb_pick_insertion_single.wrapper import (
            GalaxeaUSBEnv,
            SingleGripperPenaltyWrapper,
        )
        from serl_launcher.wrappers.serl_obs_wrappers import SERLObsWrapper
        from serl_launcher.wrappers.chunking import ChunkingWrapper
        from serl_launcher.networks.reward_classifier import load_classifier_func
        from serl_robot_infra.Galaxea_env.envs.wrappers import (
            VRInterventionWrapper,
            MultiCameraBinaryRewardClassifierWrapper,
        )

        env_cfg = GalaxeaUSBEnvConfig()

        # 1) 核心真实环境
        env = GalaxeaUSBEnv(
            config=env_cfg,
            cfg={},
            save_video=save_video,
            use_vr=use_vr,
        )

        # 2) VR 接管逻辑
        if use_vr:
            env = VRInterventionWrapper(env)

        # 3) 通用观测包装
        env = SERLObsWrapper(env, proprio_keys=self.proprio_keys)
        env = ChunkingWrapper(env, obs_horizon=1, act_exec_horizon=None)

        # 4) 视觉奖励分类器（仅在需要时开启）
        if classifier and self.classifier_keys:
            try:
                classifier_fn = load_classifier_func(
                    key=jax.random.PRNGKey(0),
                    sample=env.observation_space.sample(),
                    image_keys=self.classifier_keys,
                    ##若需要奖励，在如下目录下搜索奖励分类器ckpt
                    checkpoint_path=os.path.abspath("classifier_ckpt_single/"),
                )

                def reward_func(obs):
                    sigmoid = lambda x: 1 / (1 + jnp.exp(-x))
                    prob = sigmoid(classifier_fn(obs))
                    prob = np.asarray(jax.device_get(prob)).reshape(-1)[0]
                    return int(prob > 0.7)

                env = MultiCameraBinaryRewardClassifierWrapper(env, reward_func)

            except Exception as e:
                print(f"⚠️ 分类器加载失败（如果你还没训练它，这属于正常现象）: {e}")

        # 5) 单臂 gripper 惩罚
        env = SingleGripperPenaltyWrapper(env, penalty=-0.02)

        return env

    # ==============================
    # 11. demo 清洗
    # 单臂动作从 14 维变成 7 维，但这里逻辑不需要改
    # ==============================
    def process_demos(self, transitions):
        processed = []
        for trans in transitions:
            if np.linalg.norm(np.asarray(trans["actions"])) > 1e-4:
                processed.append(trans)
        return processed


# 导出实例，供外部直接 import 使用
env_config = GalaxeaUSBTrainConfig()